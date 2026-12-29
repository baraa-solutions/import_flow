"""
Permanent CI Drift Guard & Security Tests for Table Sync Policy Registry.

Verifies:
  1. Every table in Base.metadata.tables is classified in TABLE_SYNC_POLICIES (0 unclassified).
  2. Zero dead/stale table names exist in TABLE_SYNC_POLICIES (only alembic_version as infra).
  3. Critical security invariants: auth/secret/infra tables are NEVER REFERENCE_UPSERT.
  4. EXCLUDE tables are skipped in BOTH sync directions (preserve_target_user_data=True & False).
  5. Unclassified/unknown tables fail closed (raise RuntimeError; NEVER INSERT OR REPLACE).
  6. Disallowed SQLite column types are rejected before ALTER TABLE (SEC-07).
  7. dev -> prod sync preserves existing rows in import_companies, users,
     external_service_providers, system_parameters, import_files, suppliers.
  8. reset_clean_production_db.py imports its table lists from sync_policy.py (no hardcoded list).
"""
import ast
from pathlib import Path
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.production_sync.service import ProductionSyncService, _validate_sqlite_column_type
from modules.production_sync.sync_policy import (
    INFRA_TABLES,
    NEVER_REFERENCE_UPSERT,
    TABLE_SYNC_POLICIES,
    SyncPolicy,
    assert_policies_match_metadata,
    get_excluded_tables,
    get_operational_tables,
    get_preserved_master_tables,
    load_all_models,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module", autouse=True)
def _register_all_models():
    load_all_models(REPO_ROOT)


@pytest.fixture
def sync_service_instance():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield ProductionSyncService(db)
    finally:
        db.close()
        engine.dispose()


def _create_kv_table(db_path: Path, table_name: str, rows: list[tuple[int, str]]) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" (id INTEGER PRIMARY KEY, val TEXT);')
        conn.executemany(f'INSERT INTO "{table_name}" (id, val) VALUES (?, ?);', rows)
        conn.commit()
    finally:
        conn.close()


def _fetch_kv_rows(db_path: Path, table_name: str) -> list[tuple[int, str]]:
    conn = sqlite3.connect(db_path)
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", (table_name,)
        ).fetchone()
        if not exists:
            return []
        return conn.execute(f'SELECT id, val FROM "{table_name}" ORDER BY id;').fetchall()
    finally:
        conn.close()


# ------------------------------------------------------------------ 1 & 2. Zero drift

def test_all_metadata_tables_classified_with_zero_dead_names():
    assert_policies_match_metadata(Base.metadata)
    metadata_tables = set(Base.metadata.tables.keys())
    registered = set(TABLE_SYNC_POLICIES.keys())

    assert metadata_tables - registered == set(), "Unclassified SQLAlchemy tables detected"
    assert registered - metadata_tables == set(INFRA_TABLES), "Unexpected stale/dead names detected"


# ------------------------------------------------------------------ 3. Security invariants

def test_sensitive_tables_are_never_reference_upsert():
    required_protected = {
        "users",
        "user_permissions",
        "refresh_tokens",
        "revoked_tokens",
        "email_settings",
        "alembic_version",
    }
    assert required_protected.issubset(NEVER_REFERENCE_UPSERT)
    for table_name in required_protected:
        assert TABLE_SYNC_POLICIES[table_name] is not SyncPolicy.REFERENCE_UPSERT, (
            f"{table_name} must NEVER be REFERENCE_UPSERT"
        )


def test_excluded_tables_never_appear_in_preserved_master_or_operational():
    excluded = get_excluded_tables()
    assert {"alembic_version", "email_settings", "refresh_tokens", "revoked_tokens", "production_sync_logs", "record_locks"} == excluded
    assert excluded.isdisjoint(get_preserved_master_tables())
    assert excluded.isdisjoint(get_operational_tables())


# ------------------------------------------------------------------ 4. EXCLUDE in both directions

@pytest.mark.parametrize("preserve_target_user_data", [True, False])
def test_excluded_tables_skipped_in_both_directions(
    tmp_path: Path, sync_service_instance: ProductionSyncService, preserve_target_user_data: bool
):
    src_db = tmp_path / "src.db"
    tgt_db = tmp_path / "tgt.db"

    excluded = sorted(get_excluded_tables())
    for tbl in excluded:
        _create_kv_table(src_db, tbl, [(1, "src-secret"), (2, "src-new")])
        _create_kv_table(tgt_db, tbl, [(1, "tgt-keep")])

    res = sync_service_instance._smart_non_destructive_migrate(
        src_db, tgt_db, preserve_target_user_data=preserve_target_user_data
    )

    assert sorted(res["excluded_tables_skipped"]) == excluded
    for tbl in excluded:
        assert _fetch_kv_rows(tgt_db, tbl) == [(1, "tgt-keep")], (
            f"EXCLUDE table {tbl} was modified when preserve_target_user_data={preserve_target_user_data}"
        )


def test_excluded_table_missing_in_target_is_not_created(
    tmp_path: Path, sync_service_instance: ProductionSyncService
):
    src_db = tmp_path / "src.db"
    tgt_db = tmp_path / "tgt.db"

    _create_kv_table(src_db, "email_settings", [(1, "dev-imap-password")])
    _create_kv_table(src_db, "currencies", [(1, "USD")])
    _create_kv_table(tgt_db, "currencies", [(1, "USD")])

    sync_service_instance._smart_non_destructive_migrate(
        src_db, tgt_db, preserve_target_user_data=False
    )
    assert _fetch_kv_rows(tgt_db, "email_settings") == []


# ------------------------------------------------------------------ 5. Fail-closed unknown tables

def test_unclassified_table_fails_closed_never_replaces(
    tmp_path: Path, sync_service_instance: ProductionSyncService
):
    src_db = tmp_path / "src.db"
    tgt_db = tmp_path / "tgt.db"

    _create_kv_table(src_db, "brand_new_unclassified_table", [(1, "dev-overwrite")])
    _create_kv_table(tgt_db, "brand_new_unclassified_table", [(1, "prod-original")])

    with pytest.raises(RuntimeError, match="Unclassified table 'brand_new_unclassified_table'"):
        sync_service_instance._smart_non_destructive_migrate(
            src_db, tgt_db, preserve_target_user_data=True
        )

    assert _fetch_kv_rows(tgt_db, "brand_new_unclassified_table") == [(1, "prod-original")]


# ------------------------------------------------------------------ 6. SEC-07 column type allowlist

@pytest.mark.parametrize(
    "valid_type",
    ["INTEGER", "TEXT", "VARCHAR(255)", "NUMERIC(12, 4)", "BOOLEAN", "DATETIME", "JSON", "FLOAT"],
)
def test_validate_sqlite_column_type_accepts_allowlisted(valid_type: str):
    assert _validate_sqlite_column_type(valid_type) == valid_type.upper()


@pytest.mark.parametrize(
    "bad_type",
    [
        "",
        "TEXT; DROP TABLE users; --",
        "TEXT DEFAULT 'x'",
        "UNKNOWN_CUSTOM_TYPE",
        "INTEGER CHECK (1=1)",
    ],
)
def test_validate_sqlite_column_type_rejects_unsafe(bad_type: str):
    with pytest.raises(ValueError):
        _validate_sqlite_column_type(bad_type)


# ------------------------------------------------------------------ 7. Preserve critical prod rows on dev -> prod

@pytest.mark.parametrize(
    "protected_table",
    [
        "import_companies",
        "users",
        "external_service_providers",
        "system_parameters",
        "import_files",
        "suppliers",
    ],
)
def test_dev_to_prod_sync_preserves_existing_rows(
    tmp_path: Path, sync_service_instance: ProductionSyncService, protected_table: str
):
    dev_db = tmp_path / "dev.db"
    prod_db = tmp_path / "prod.db"

    _create_kv_table(dev_db, protected_table, [(1, "dev-dummy"), (2, "dev-new")])
    _create_kv_table(prod_db, protected_table, [(1, "prod-real-value")])

    res = sync_service_instance._smart_non_destructive_migrate(
        dev_db, prod_db, preserve_target_user_data=True
    )

    assert res["status"] == "migrated_safely"
    assert _fetch_kv_rows(prod_db, protected_table) == [
        (1, "prod-real-value"),
        (2, "dev-new"),
    ]


def test_reference_upsert_updates_rows_on_dev_to_prod(
    tmp_path: Path, sync_service_instance: ProductionSyncService
):
    dev_db = tmp_path / "dev.db"
    prod_db = tmp_path / "prod.db"

    _create_kv_table(dev_db, "currencies", [(1, "USD-updated"), (2, "EUR")])
    _create_kv_table(prod_db, "currencies", [(1, "USD-old")])

    res = sync_service_instance._smart_non_destructive_migrate(
        dev_db, prod_db, preserve_target_user_data=True
    )

    assert res["status"] == "migrated_safely"
    assert _fetch_kv_rows(prod_db, "currencies") == [(1, "USD-updated"), (2, "EUR")]


# ------------------------------------------------------------------ 8. reset_clean_production_db uses sync_policy

def test_reset_clean_production_db_imports_from_sync_policy_without_hardcoded_lists():
    script_path = REPO_ROOT / "reset_clean_production_db.py"
    source = script_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(script_path))

    imported_sync_policy = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "modules.production_sync.sync_policy":
            imported_names = {alias.name for alias in node.names}
            if {"get_operational_tables", "get_preserved_master_tables"}.issubset(imported_names):
                imported_sync_policy = True
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("MASTER_TABLES", "OPERATIONAL_TABLES"):
                    assert not isinstance(node.value, (ast.List, ast.Set, ast.Tuple)), (
                        f"{target.id} must not be a hardcoded literal in reset_clean_production_db.py"
                    )

    assert imported_sync_policy, (
        "reset_clean_production_db.py must import get_operational_tables and "
        "get_preserved_master_tables from modules.production_sync.sync_policy"
    )


@pytest.mark.parametrize(
    "relative_script",
    [
        "scripts/prepare_uat_environment.py",
        "scripts/prepare_clean_production_database.py",
    ],
)
def test_prep_scripts_derive_table_lists_from_sync_policy_without_hardcoded_literals(relative_script: str):
    import importlib

    script_path = REPO_ROOT / relative_script
    source = script_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(script_path))

    imported_sync_policy = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "modules.production_sync.sync_policy":
            imported_names = {alias.name for alias in node.names}
            if {"get_operational_tables", "get_preserved_master_tables", "get_excluded_tables"}.issubset(imported_names):
                imported_sync_policy = True
        for target_node in (
            node.targets if isinstance(node, ast.Assign)
            else ([node.target] if isinstance(node, ast.AnnAssign) else [])
        ):
            if isinstance(target_node, ast.Name) and target_node.id in (
                "MASTER_DATA_TABLES",
                "MASTER_TABLES",
                "OPERATIONAL_TABLES",
                "PRESERVED_TABLES",
                "EXCLUDED_TABLES",
            ):
                assert not isinstance(node.value, (ast.List, ast.Set, ast.Tuple)), (
                    f"{target_node.id} must not be a hardcoded literal in {relative_script}"
                )
                if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name):
                    assert node.value.func.id not in ("set", "frozenset", "list", "tuple"), (
                        f"{target_node.id} must not be a hardcoded {node.value.func.id}(...) in {relative_script}"
                    )

    assert imported_sync_policy, (
        f"{relative_script} must import table-policy helpers from modules.production_sync.sync_policy"
    )

    module_name = relative_script[:-3].replace("/", ".")
    mod = importlib.import_module(module_name)
    operational = get_operational_tables()
    preserved = get_preserved_master_tables()
    excluded = get_excluded_tables()
    seed_once = {t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.SEED_ONCE}
    ref_upsert = {t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.REFERENCE_UPSERT}

    assert mod.OPERATIONAL_TABLES == operational
    assert mod.PRESERVED_TABLES == preserved
    assert mod.EXCLUDED_TABLES == excluded
    assert mod.PRESERVED_TABLES.isdisjoint(excluded)
    if hasattr(mod, "MASTER_DATA_TABLES"):
        assert mod.MASTER_DATA_TABLES == preserved
        assert mod.MASTER_DATA_TABLES.isdisjoint(excluded)
    assert mod.OPERATIONAL_TABLES.isdisjoint(seed_once)
    assert mod.OPERATIONAL_TABLES.isdisjoint(ref_upsert)
    assert mod.OPERATIONAL_TABLES.isdisjoint(excluded)
    assert mod.OPERATIONAL_TABLES.isdisjoint(mod.PRESERVED_TABLES)
