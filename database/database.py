import logging
import os
from pathlib import Path
from typing import Optional

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from utils.db_safety import app_base_dir, is_frozen_build, sqlite_path_from_url

logger = logging.getLogger(__name__)

# Frozen build: the executable's folder (never sys._MEIPASS); dev: the repo root.
BASE_DIR = app_base_dir()


def _sqlite_path_from_url(database_url: Optional[str], base_dir: Optional[Path] = None) -> Optional[Path]:
    """Compatibility wrapper around utils.db_safety.sqlite_path_from_url."""
    return sqlite_path_from_url(database_url, base_dir=base_dir if base_dir is not None else BASE_DIR)


def _same_file_fail_closed(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except (OSError, ValueError):
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _is_test_mode() -> bool:
    return bool(os.getenv("PYTEST_CURRENT_TEST")) or os.getenv("IMPORTFLOW_TEST_MODE") == "1"


def assert_not_live_db_during_tests(db_path: object) -> None:
    """Refuse to open the canonical live or installed production database during tests."""
    if not _is_test_mode():
        return
    if db_path is None:
        return
    raw = str(db_path).strip()
    if not raw or raw.lower() == ":memory:":
        return
    raw_target = Path(raw)
    candidate_targets = [raw_target] if raw_target.is_absolute() else [BASE_DIR / raw_target, Path.cwd() / raw_target]

    protected_paths = [
        Path(__file__).resolve().parent.parent / "sorour_logistics.db",
    ]
    base_dir_db = app_base_dir() / "sorour_logistics.db"
    if not is_frozen_build() or base_dir_db.exists():
        protected_paths.append(base_dir_db)
    try:
        from scripts.db_script_guard import installed_app_db_paths
        protected_paths.extend(installed_app_db_paths())
    except ImportError:
        # In minimal/frozen environments scripts/ may not be bundled; repo root check still holds.
        pass

    for target in candidate_targets:
        for live in protected_paths:
            if _same_file_fail_closed(target, live):
                raise RuntimeError(
                    f"Refusing to access live database '{target}' during tests "
                    "(PYTEST_CURRENT_TEST or IMPORTFLOW_TEST_MODE=1 is active). "
                    "Point DATABASE_PATH / DATABASE_URL to an isolated temporary copy."
                )


_env_db_path = os.getenv("DATABASE_PATH")
DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL:
    # Normalize legacy postgres:// URI to standard postgresql:// for SQLAlchemy 2.0
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    _url_sqlite_path = _sqlite_path_from_url(DATABASE_URL, base_dir=BASE_DIR)
    if _url_sqlite_path is not None:
        DB_PATH = str(_url_sqlite_path)
    else:
        DB_PATH = _env_db_path or str(BASE_DIR / "sorour_logistics.db")
else:
    DB_PATH = _env_db_path or str(BASE_DIR / "sorour_logistics.db")
    DATABASE_URL = f"sqlite:///{Path(DB_PATH).as_posix()}"

IS_SQLITE = DATABASE_URL.lower().split("://", 1)[0].split("+", 1)[0] == "sqlite"

# Create Engine with Optimized Connection Pooling for Concurrency
if IS_SQLITE:
    _engine_sqlite_path = _sqlite_path_from_url(DATABASE_URL, base_dir=BASE_DIR)
    _engine_sqlite_cwd_path = _sqlite_path_from_url(DATABASE_URL, base_dir=Path.cwd())
    if _engine_sqlite_path is not None:
        assert_not_live_db_during_tests(_engine_sqlite_path)
    if _engine_sqlite_cwd_path is not None and (
        _engine_sqlite_path is None or not _same_file_fail_closed(_engine_sqlite_cwd_path, _engine_sqlite_path)
    ):
        assert_not_live_db_during_tests(_engine_sqlite_cwd_path)

    engine = create_engine(
        DATABASE_URL,
        echo=False,
        pool_size=20,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
        connect_args={
            "check_same_thread": False,
            "timeout": 30,
        }
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        if _engine_sqlite_path is not None:
            assert_not_live_db_during_tests(_engine_sqlite_path)
        if _engine_sqlite_cwd_path is not None and (
            _engine_sqlite_path is None or not _same_file_fail_closed(_engine_sqlite_cwd_path, _engine_sqlite_path)
        ):
            assert_not_live_db_during_tests(_engine_sqlite_cwd_path)
        cursor = dbapi_connection.cursor()
        try:
            # WAL mode allows concurrent readers while writing
            cursor.execute("PRAGMA journal_mode = WAL;")
            cursor.execute("PRAGMA synchronous = NORMAL;")
            # Foreign key constraints enforcement for relational integrity
            cursor.execute("PRAGMA foreign_keys = ON;")
            # Prevent "database is locked" errors by waiting up to 30s for locks to clear
            cursor.execute("PRAGMA busy_timeout = 30000;")
            # Expand page cache from default 2MB to 64MB (-64000 KiB)
            cursor.execute("PRAGMA cache_size = -64000;")
            # Memory-mapped I/O (256 MB) for lightning-fast reads
            cursor.execute("PRAGMA mmap_size = 268435456;")
            # Keep temp tables and sorting structures in RAM
            cursor.execute("PRAGMA temp_store = MEMORY;")
        except Exception as exc:
            logger.exception("Failed to execute SQLite PRAGMA initialization: %s", exc)
        finally:
            cursor.close()
else:
    # Enterprise PostgreSQL Engine with connection recycling and health pre-ping
    engine = create_engine(
        DATABASE_URL,
        echo=False,
        pool_size=20,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True,
    )


# Create Session
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# Base Class for all Models with standard naming convention
convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
metadata = MetaData(naming_convention=convention)
Base = declarative_base(metadata=metadata)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()