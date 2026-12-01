import atexit
import gc
import os
import shutil
import tempfile
import pytest

# Set required environment variables BEFORE any module imports
# SECRET_KEY must be at least 32 chars (enforced by settings.py)
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-tests-only-32chars")
os.environ["ALLOW_DEV_AUTH_BYPASS"] = "true"
os.environ.setdefault("ENABLE_API_DOCS", "false")

# The session database lives in its own temporary folder: startup snapshots and pre_migration backups
# land in <folder>/backups (next to the DB) and are removed with the folder at session end, instead of
# accumulating as protected files in %TEMP%\backups.
test_db_dir = tempfile.mkdtemp(prefix="importflow_test_db_")
test_db_path = os.path.join(test_db_dir, "test_session.db")
open(test_db_path, "wb").close()

os.environ["DATABASE_PATH"] = test_db_path
# database.database prefers DATABASE_URL over DATABASE_PATH: never let an inherited URL point the session
# engine at a real database.
os.environ.pop("DATABASE_URL", None)

from database.database import Base, engine, SessionLocal, get_db

# Import all SQLAlchemy models to register them in Base.metadata
import modules.import_companies.model
import modules.suppliers.model
import modules.external_service_providers.model
import modules.users.model
import modules.audit_logs.model
import modules.incoterms.model
import modules.customs_tariff.model
import modules.transport_locations.model
import modules.currencies.model
import modules.projects.model
import modules.purchase_orders.model
import modules.cbm_calculator.model
import modules.shipping_scenarios.model
import modules.customs_consultation.model
import modules.freight_quotations.model
import modules.customs_clearance_quotations.model
import modules.financial_approval.model
import modules.import_documentation.model
import modules.import_files.model
import modules.freight_booking.model
import modules.cargo_shipping.model
import modules.customs_clearance.model
import modules.warehouse_receiving.model
import modules.financial_settlement.model
import modules.file_closure.model
import modules.notifications.model
import modules.smart_tasks.model
import modules.shipment_updates.model
import modules.demurrage_detention.model
import modules.smart_document_upload.model
import modules.docs_customs_approval.model
import modules.cargox.model
import modules.original_documents_collection.model
import modules.smart_email_listener.model
import modules.expense_catalog.model
import modules.logistics_invoices.model
import modules.bank_form4.model
import modules.broker_custody.model
import modules.port_storage.model
import modules.customs_abandonment.model
import database.models

@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    # Build all tables in the temporary database
    Base.metadata.create_all(bind=engine)
    # models == head schema: stamp so a later `import main` sees AT_HEAD and takes no pre_migration backup.
    from database.migration_runner import stamp_head

    stamp_head(engine)
    yield
    # Cleanup after test session: release pooled and leaked connections first (Windows keeps open files
    # locked); anything still locked is retried at interpreter exit.
    engine.dispose()
    gc.collect()
    shutil.rmtree(test_db_dir, ignore_errors=True)
    if os.path.exists(test_db_dir):
        atexit.register(shutil.rmtree, test_db_dir, True)


@pytest.fixture(scope="session", autouse=True)
def seed_standard_incoterms(setup_test_database):
    """Shared fixture: seeds standard Incoterms (CIF, FOB, EXW, CFR, etc.) into the session test database."""
    from modules.incoterms.model import Incoterm

    session = SessionLocal()
    try:
        standard_incoterms = [
            ("CIF", "Cost, Insurance and Freight"),
            ("FOB", "Free On Board"),
            ("EXW", "Ex Works"),
            ("CFR", "Cost and Freight"),
            ("CIP", "Carriage and Insurance Paid To"),
            ("CPT", "Carriage Paid To"),
            ("DAP", "Delivered at Place"),
            ("DDP", "Delivered Duty Paid"),
            ("DPU", "Delivered at Place Unloaded"),
            ("FAS", "Free Alongside Ship"),
            ("FCA", "Free Carrier"),
        ]
        for code, name in standard_incoterms:
            if not session.query(Incoterm).filter_by(incoterm_code=code).first():
                session.add(Incoterm(incoterm_code=code, incoterm_name=name, is_active=True))
        session.commit()
        yield
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture(scope="session", autouse=True)
def seed_standard_currencies(setup_test_database):
    """Shared fixture: seeds standard currencies (USD, EGP) and default rate into the session test database."""
    from datetime import date
    from modules.currencies.model import Currency, ExchangeRate

    session = SessionLocal()
    try:
        usd = session.query(Currency).filter_by(currency_code="USD").first()
        if not usd:
            usd = Currency(
                currency_code="USD",
                currency_name="US Dollar",
                currency_symbol="$",
                is_base_currency=False,
                decimal_places=2,
                is_active=True,
            )
            session.add(usd)
            session.flush()

        egp = session.query(Currency).filter_by(currency_code="EGP").first()
        if not egp:
            egp = Currency(
                currency_code="EGP",
                currency_name="Egyptian Pound",
                currency_symbol="EGP",
                is_base_currency=True,
                decimal_places=2,
                is_active=True,
            )
            session.add(egp)
            session.flush()

        if not session.query(ExchangeRate).filter_by(currency_id=usd.currency_id).first():
            session.add(
                ExchangeRate(
                    currency_id=usd.currency_id,
                    effective_date=date.today(),
                    commercial_rate=50.0,
                    customs_rate=50.0,
                    is_active=True,
                )
            )

        session.commit()
        yield
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture(scope="session", autouse=True)
def seed_standard_admin_user(setup_test_database):
    """Shared fixture: seeds standard system users (admin with initial password) into session test database."""
    from database.master_data_sync_service import MasterDataSyncService

    session = SessionLocal()
    try:
        MasterDataSyncService(session).sync_system_users()
        session.commit()
        yield
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture(autouse=True)
def reset_dependency_overrides():
    """Autouse fixture: ensures app.dependency_overrides does not leak between tests."""
    yield
    try:
        from main import app
        app.dependency_overrides.clear()
    except Exception:
        pass


# ─── Dev-bypass test seam ─────────────────────────────────────────────────────
# Most TestClient tests override get_db with an empty (or table-less) database and call routes without a
# token, relying on ALLOW_DEV_AUTH_BYPASS=true. Now that routers require auth, the bypass would find no user
# and return 401. This seam keeps the real bypass lookup and, only when it yields nothing (or the test DB has
# no users table), returns a transient ADMIN user that is never persisted.
# Tests that need the strict behaviour patch modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS to False, which
# short-circuits before this seam is reached.
# The seam also pins modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS to True for the session, so the suite
# behaves the same whatever the environment says: the CI gates (scripts/ci/guardrails.py scratch_env,
# .github/workflows/full_tests.yml) export ALLOW_DEV_AUTH_BYPASS=false, which beats the setdefault above and
# would turn every token-less TestClient call into 401 "Missing Authorization header". Only the module
# attribute is pinned: settings.ALLOW_DEV_AUTH_BYPASS / resolve_dev_auth_bypass and subprocess tests still see
# the real environment, and a test's own monkeypatch to False still wins (and is undone after that test).
import modules.auth.permissions as _auth_permissions  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from modules.users.model import User as _User  # noqa: E402


def _transient_test_admin() -> _User:
    return _User(username="test-admin", full_name="Test Admin", role="ADMIN", is_active=True)


@pytest.fixture(scope="session", autouse=True)
def dev_bypass_test_admin_seam():
    original = _auth_permissions._dev_bypass_fallback_user

    def _wrapped(db, x_user_role=None, x_user_name=None):
        try:
            user = original(db, x_user_role, x_user_name)
        except SQLAlchemyError:
            db.rollback()
            user = None
        return user if user is not None else _transient_test_admin()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_auth_permissions, "ALLOW_DEV_AUTH_BYPASS", True)
        mp.setattr(_auth_permissions, "_dev_bypass_fallback_user", _wrapped)
        yield


@pytest.fixture(autouse=True)
def reset_currency_cache_each_test():
    """Ensure in-memory currency and exchange rate cache never leaks between test cases."""
    from modules.currencies.service import clear_currency_cache
    clear_currency_cache()
    yield
    clear_currency_cache()


@pytest.fixture
def db_session():
    """Provides a transactional database session for unit tests."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def select_shard_items(items, shard_index: int, shard_total: int):
    """Deterministically partition collected pytest items across shard_total shards."""
    if shard_total < 1:
        raise ValueError(f"IMPORTFLOW_PYTEST_SHARD_TOTAL must be >= 1, got {shard_total}")
    if not (0 <= shard_index < shard_total):
        raise ValueError(
            f"IMPORTFLOW_PYTEST_SHARD_INDEX must be in [0, {shard_total - 1}], got {shard_index}"
        )
    ordered = sorted(
        enumerate(items),
        key=lambda pair: (pair[1].nodeid.split("::", 1)[0], pair[0]),
    )
    selected = []
    deselected = []
    for rank, (_, item) in enumerate(ordered):
        if rank % shard_total == shard_index:
            selected.append(item)
        else:
            deselected.append(item)
    return selected, deselected


def pytest_collection_modifyitems(config, items):
    """Filter tests to a single shard when IMPORTFLOW_PYTEST_SHARD_* env vars are set."""
    raw_index = os.environ.get("IMPORTFLOW_PYTEST_SHARD_INDEX")
    raw_total = os.environ.get("IMPORTFLOW_PYTEST_SHARD_TOTAL")
    if raw_index is None and raw_total is None:
        return
    if raw_index is None or raw_total is None:
        raise pytest.UsageError(
            "Both IMPORTFLOW_PYTEST_SHARD_INDEX and IMPORTFLOW_PYTEST_SHARD_TOTAL must be set together."
        )
    try:
        shard_index = int(raw_index)
        shard_total = int(raw_total)
        selected, deselected = select_shard_items(items, shard_index, shard_total)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if deselected:
        config.hook.pytest_deselected(items=deselected)
    items[:] = selected
