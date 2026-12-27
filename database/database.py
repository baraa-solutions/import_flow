import logging
import os
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from utils.db_safety import app_base_dir

logger = logging.getLogger(__name__)

# Frozen build: the executable's folder (never sys._MEIPASS); dev: the repo root.
BASE_DIR = app_base_dir()


def _sqlite_path_from_url(database_url: Optional[str], base_dir: Optional[Path] = None) -> Optional[Path]:
    """Extract a filesystem Path from a SQLite DATABASE_URL, or None for non-SQLite / in-memory URLs."""
    if not database_url:
        return None
    raw = database_url.strip()
    if "://" not in raw:
        return None
    scheme, rest = raw.split("://", 1)
    if scheme.lower().split("+", 1)[0] != "sqlite":
        return None
    path_part = unquote(rest.split("#", 1)[0].split("?", 1)[0])
    if path_part.lstrip("/").lower().startswith("file:"):
        path_part = path_part.lstrip("/")[5:]
    if not path_part or path_part == "/" or path_part.lower() in (":memory:", "/:memory:"):
        return None
    if path_part.startswith("/") and not path_part.startswith("//"):
        candidate = path_part[1:]
    elif path_part.startswith("//"):
        stripped = path_part.lstrip("/")
        if len(stripped) >= 2 and stripped[1] == ":" and stripped[0].isalpha():
            candidate = stripped
        else:
            candidate = "/" + stripped
    else:
        candidate = path_part
    if len(candidate) >= 3 and candidate[0] == "/" and candidate[1].isalpha() and candidate[2] == ":":
        candidate = candidate[1:]
    if not candidate or candidate.lower() == ":memory:":
        return None
    p = Path(candidate)
    if not p.is_absolute():
        p = (base_dir if base_dir is not None else BASE_DIR) / p
    return p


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
    target = Path(raw)
    if not target.is_absolute():
        target = BASE_DIR / target

    protected_paths = [
        app_base_dir() / "sorour_logistics.db",
        Path(__file__).resolve().parent.parent / "sorour_logistics.db",
    ]
    try:
        from scripts.db_script_guard import installed_app_db_paths
        protected_paths.extend(installed_app_db_paths())
    except Exception:
        # In minimal/frozen environments scripts/ may not be bundled; repo root check still holds.
        pass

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
    if _engine_sqlite_path is not None:
        assert_not_live_db_during_tests(_engine_sqlite_path)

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