import logging
import os
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, quote, unquote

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


def _is_in_memory_sqlite_url(database_url: Optional[str]) -> bool:
    """True for ':memory:', 'sqlite:///:memory:', 'sqlite://', or SQLite URLs with mode=memory."""
    if not database_url:
        return False
    raw = database_url.strip()
    if not raw:
        return False
    if raw.lower() == ":memory:":
        return True
    if "://" not in raw:
        return False
    scheme, rest = raw.split("://", 1)
    if scheme.lower().split("+", 1)[0] != "sqlite":
        return False
    before_frag, _fsep, _frag = rest.partition("#")
    raw_path, _qsep, query = before_frag.partition("?")
    if query:
        modes = [m.lower() for m in parse_qs(query).get("mode", [])]
        if "memory" in modes:
            return True
    path_lower = unquote(raw_path).strip().lower()
    if path_lower.lstrip("/").startswith("file:"):
        path_lower = path_lower.lstrip("/")[5:]
    return path_lower in ("", "/", ":memory:", "/:memory:")


def _normalize_sqlite_target_path(raw: object) -> Optional[Path]:
    """Normalize a filesystem path or ``file:`` SQLite URI; return None for empty or in-memory targets."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() == ":memory:":
        return None
    is_file_uri = text.lower().startswith("file:")
    if is_file_uri or "?" in text:
        before_frag, _fsep, _frag = text.partition("#")
        path_part, _qsep, query = before_frag.partition("?")
        if query:
            modes = [m.lower() for m in parse_qs(query).get("mode", [])]
            if "memory" in modes:
                return None
        if is_file_uri:
            body = unquote(path_part[5:])
            if body.startswith("///"):
                stripped = body[3:]
                body = stripped if (len(stripped) >= 2 and stripped[1] == ":" and stripped[0].isalpha()) else "/" + stripped
            elif body.startswith("//"):
                stripped = body[2:]
                if stripped.lower().startswith("localhost/"):
                    stripped = stripped[len("localhost/"):]
                body = stripped if (len(stripped) >= 2 and stripped[1] == ":" and stripped[0].isalpha()) else "/" + stripped
            elif body.startswith("/") and len(body) >= 3 and body[1].isalpha() and body[2] == ":":
                body = body[1:]
            decoded = body
        else:
            decoded = unquote(path_part)
    else:
        # Plain filename: preserve literal '#' characters (e.g. "foo#bar.db").
        decoded = text
    if not decoded or decoded.strip().lower() == ":memory:":
        return None
    return Path(decoded)


def assert_not_live_db_during_tests(db_path: object, *, opening: bool = False) -> None:
    """Refuse to open the canonical live or installed production database during tests."""
    if not _is_test_mode():
        return
    raw_target = _normalize_sqlite_target_path(db_path)
    if raw_target is None:
        return
    candidate_targets = [raw_target] if raw_target.is_absolute() else [BASE_DIR / raw_target, Path.cwd() / raw_target]

    protected_paths = [
        Path(__file__).resolve().parent.parent / "sorour_logistics.db",
    ]
    # Frozen path-discovery probes can import the module with a missing
    # app DB. Never let that exception carry over to a real DBAPI open.
    for folder in {BASE_DIR, app_base_dir()}:
        candidate = folder / "sorour_logistics.db"
        if opening or not is_frozen_build() or candidate.exists():
            protected_paths.append(candidate)
    try:
        from scripts.db_script_guard import installed_app_db_paths
    except ImportError as exc:
        logger.error("Failed to import scripts.db_script_guard.installed_app_db_paths: %s", exc)
        raise RuntimeError(
            "Refusing to access database during tests: safety guard "
            "scripts.db_script_guard.installed_app_db_paths could not be imported."
        ) from exc
    protected_paths.extend(installed_app_db_paths())

    for target in candidate_targets:
        for live in protected_paths:
            if _same_file_fail_closed(target, live):
                raise RuntimeError(
                    f"Refusing to access live database '{target}' during tests "
                    "(PYTEST_CURRENT_TEST or IMPORTFLOW_TEST_MODE=1 is active). "
                    "Point DATABASE_PATH / DATABASE_URL to an isolated temporary copy."
                )


def _pin_relative_sqlite_url(database_url: str, *, base_dir: Path) -> str:
    """Pin a relative file-based SQLite URL to ``base_dir`` while preserving ``file:``, query and fragment."""
    if "://" not in database_url:
        return database_url
    scheme, rest = database_url.split("://", 1)
    if scheme.lower().split("+", 1)[0] != "sqlite":
        return database_url
    if _is_in_memory_sqlite_url(database_url):
        return database_url
    before_frag, frag_sep, fragment = rest.partition("#")
    raw_path, query_sep, query = before_frag.partition("?")
    parsed = _sqlite_path_from_url(database_url, base_dir=base_dir)
    if parsed is None:
        return database_url
    stripped = raw_path
    has_file_prefix = False
    if stripped.lstrip("/").lower().startswith("file:"):
        has_file_prefix = True
        stripped = stripped.lstrip("/")[5:]
    if stripped.startswith("/") and not stripped.startswith("//"):
        candidate = stripped[1:]
    elif stripped.startswith("//"):
        s = stripped.lstrip("/")
        candidate = s if (len(s) >= 2 and s[1] == ":" and s[0].isalpha()) else "/" + s
    else:
        candidate = stripped
    if len(candidate) >= 3 and candidate[0] == "/" and candidate[1].isalpha() and candidate[2] == ":":
        candidate = candidate[1:]
    if Path(candidate).is_absolute():
        return database_url
    # SQLAlchemy passes plain SQLite filenames through literally. Only a
    # SQLite file URI interprets percent escapes (notably non-ASCII names).
    filename = parsed.resolve().as_posix()
    if has_file_prefix:
        filename = "file:" + quote(filename, safe="/: ")
    rebuilt = f"{scheme}:///{filename}"
    if query_sep:
        rebuilt += f"?{query}"
    if frag_sep:
        rebuilt += f"#{fragment}"
    return rebuilt


_raw_env_db_path = os.getenv("DATABASE_PATH")
_env_db_path = _raw_env_db_path.strip() if _raw_env_db_path and _raw_env_db_path.strip() else None
_env_db_file = None if (_env_db_path and _env_db_path.lower() == ":memory:") else _env_db_path
DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL:
    # Normalize legacy postgres:// URI to standard postgresql:// for SQLAlchemy 2.0
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    if _is_in_memory_sqlite_url(DATABASE_URL):
        DB_PATH = ":memory:"
    else:
        _url_sqlite_base_path = _sqlite_path_from_url(DATABASE_URL, base_dir=BASE_DIR)
        _url_sqlite_cwd_path = _sqlite_path_from_url(DATABASE_URL, base_dir=Path.cwd())
        if _url_sqlite_cwd_path is not None:
            if _url_sqlite_base_path is not None and not _same_file_fail_closed(_url_sqlite_base_path, _url_sqlite_cwd_path):
                assert_not_live_db_during_tests(_url_sqlite_base_path)
            DATABASE_URL = _pin_relative_sqlite_url(DATABASE_URL, base_dir=Path.cwd())
            _pinned_sqlite_path = _sqlite_path_from_url(DATABASE_URL, base_dir=Path.cwd())
            DB_PATH = str(_pinned_sqlite_path) if _pinned_sqlite_path is not None else str(_url_sqlite_cwd_path.resolve())
        else:
            DB_PATH = _env_db_file or str(BASE_DIR / "sorour_logistics.db")
else:
    if _env_db_path and _env_db_path.lower() == ":memory:":
        DB_PATH = ":memory:"
        DATABASE_URL = "sqlite:///:memory:"
    elif _env_db_path:
        _env_candidate = Path(_env_db_path)
        if not _env_candidate.is_absolute():
            _env_candidate = (Path.cwd() / _env_candidate).resolve()
        DB_PATH = str(_env_candidate)
        DATABASE_URL = f"sqlite:///{Path(DB_PATH).as_posix()}"
    else:
        DB_PATH = str(BASE_DIR / "sorour_logistics.db")
        DATABASE_URL = f"sqlite:///{Path(DB_PATH).as_posix()}"

IS_SQLITE = DATABASE_URL.lower().split("://", 1)[0].split("+", 1)[0] == "sqlite"
_IS_IN_MEMORY_SQLITE = IS_SQLITE and _is_in_memory_sqlite_url(DATABASE_URL)


def _check_engine_sqlite_targets(cargs: tuple = ()) -> None:
    if _engine_sqlite_path is not None:
        assert_not_live_db_during_tests(_engine_sqlite_path)
    if not _is_in_memory_sqlite_url(DATABASE_URL):
        _connect_cwd_path = _sqlite_path_from_url(DATABASE_URL, base_dir=Path.cwd())
        if _connect_cwd_path is not None and (
            _engine_sqlite_path is None or not _same_file_fail_closed(_connect_cwd_path, _engine_sqlite_path)
        ):
            assert_not_live_db_during_tests(_connect_cwd_path)
    if cargs:
        assert_not_live_db_during_tests(cargs[0], opening=True)


# Create Engine with Optimized Connection Pooling for Concurrency
if IS_SQLITE:
    if _IS_IN_MEMORY_SQLITE:
        _engine_sqlite_path = None
        _engine_sqlite_cwd_path = None
    else:
        _engine_sqlite_path = _sqlite_path_from_url(DATABASE_URL, base_dir=BASE_DIR)
        _engine_sqlite_cwd_path = _sqlite_path_from_url(DATABASE_URL, base_dir=Path.cwd())
        if _engine_sqlite_path is not None:
            assert_not_live_db_during_tests(_engine_sqlite_path)
        if _engine_sqlite_cwd_path is not None and (
            _engine_sqlite_path is None or not _same_file_fail_closed(_engine_sqlite_cwd_path, _engine_sqlite_path)
        ):
            assert_not_live_db_during_tests(_engine_sqlite_cwd_path)

    _engine_kwargs = {
        "echo": False,
        "pool_recycle": 1800,
        "connect_args": {
            "check_same_thread": False,
            "timeout": 30,
        },
    }
    if not _IS_IN_MEMORY_SQLITE and _engine_sqlite_path is not None:
        _engine_kwargs.update({
            "pool_size": 20,
            "max_overflow": 20,
            "pool_timeout": 30,
        })
    engine = create_engine(DATABASE_URL, **_engine_kwargs)

    @event.listens_for(engine, "do_connect")
    def _assert_not_live_before_connect(dialect, conn_rec, cargs, cparams):
        _check_engine_sqlite_targets(cargs)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        _check_engine_sqlite_targets()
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