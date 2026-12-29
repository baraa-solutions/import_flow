"""Inspect an offline UAT copy. Creation and reset are disabled pending the sync-policy review.

    python scripts/prepare_uat_environment.py --status --db <offline-uat-copy>
"""
import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.db_script_guard import (  # noqa: E402
    EXIT_REFUSED,
    UnsafeTargetError,
    add_target_arguments,
)

_DISABLED_REASON = (
    "DISABLED: hardcoded MASTER_DATA_TABLES can wipe SEED_ONCE/REFERENCE_UPSERT tables. "
    "Refusing to run until derived from modules.production_sync.sync_policy."
)

# Keep the conventional names for callers that import them.
PROD_DB = ROOT_DIR / "sorour_logistics.db"
UAT_DB = ROOT_DIR / "sorour_logistics_uat.db"


# Legacy categories for the status display only. Never use these to decide what to delete.
MASTER_DATA_TABLES = {
    "users",
    "roles",
    "permissions",
    "role_permissions",
    "user_permissions",
    "customs_tariffs",
    "preferential_agreements",
    "fee_codes",
    "incoterms",
    "cost_items",
    "incoterm_responsibilities",
    "currencies",
    "exchange_rates",
    "transport_locations",
    "countries",
    "cities",
    "import_companies",
    "suppliers",
    "external_service_providers",
    "package_types",
    "units_of_measure",
    "clearance_expense_types",
    "demurrage_policies",
    "demurrage_rules",
    "port_demurrage_tariff",
    "projects",
    "expense_catalog",
    "container_specs",
    "step_configs",
    "guide_entries",
    "guide_entry_scopes",
    "alembic_version",
}


def create_uat_database(
    target_db: Optional[Path] = None,
    source_db: Optional[Path] = None,
    *,
    force: bool = False,
    confirm: bool = False,
    backups_dir: Optional[Path] = None,
) -> bool:
    """Refuse creation before inspecting either source or destination."""
    raise UnsafeTargetError(_DISABLED_REASON)


def reset_uat_database(
    target_db: Optional[Path] = None,
    source_db: Optional[Path] = None,
    *,
    confirm: bool = False,
    backups_dir: Optional[Path] = None,
) -> bool:
    """Refuse reset even when an explicit confirmation was provided."""
    raise UnsafeTargetError(_DISABLED_REASON)


def status_uat(uat_db: Optional[Path] = None) -> bool:
    """Inspect a closed, standalone copy without creating SQLite files or taking write locks."""
    uat_path = Path(uat_db) if uat_db else UAT_DB
    if not uat_path.is_file():
        print(f"[STATUS] UAT Database ({uat_path.name}) DOES NOT EXIST.")
        return False

    uat_path = uat_path.resolve()
    # mode=ro alone can still create -wal/-shm. Immutable reads ignore pending
    # changes, so refuse a copy with sidecars instead of reporting stale data.
    if any(Path(f"{uat_path}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        print("[STATUS] Cannot verify an active or incomplete copy. Use a closed standalone snapshot.")
        return False
    uri = uat_path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        return _print_status(conn, uat_path)


def _print_status(conn: sqlite3.Connection, uat_path: Path) -> bool:
    cursor = conn.cursor()
    existing_tables = [r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]

    print("================================================================================")
    print("              Sorour Logistics ERP — UAT Environment Status                     ")
    print("================================================================================")
    print(f" File Location : {uat_path}")
    print(f" Size          : {uat_path.stat().st_size:,} bytes")
    print("--------------------------------------------------------------------------------")
    print(" Operational Tables (sample of up to 8, not a full readiness check):")
    clean = True
    operational_tables = [t for t in existing_tables if t not in MASTER_DATA_TABLES and t != "sqlite_sequence"]
    for t in operational_tables[:8]:
        quoted = t.replace('"', '""')
        cnt = cursor.execute(f'SELECT COUNT(*) FROM "{quoted}"').fetchone()[0]
        status_str = "[CLEAN]" if cnt == 0 else f"[DATA PRESENT: {cnt}]"
        if cnt > 0:
            clean = False
        print(f"  {status_str:<20} {t:<30}: {cnt} rows")

    print("--------------------------------------------------------------------------------")
    print(" Master Data Tables (Baseline):")
    for t in ["users", "customs_tariffs", "incoterms", "currencies", "import_companies"]:
        if t in existing_tables:
            cnt = cursor.execute(f"SELECT COUNT(*) FROM {t};").fetchone()[0]
            print(f"  [SEEDED]             {t:<30}: {cnt} rows")

    print("================================================================================")
    return clean


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=_DISABLED_REASON)
    parser.add_argument("--init", action="store_true", help="Disabled: UAT initialization")
    parser.add_argument("--reset", action="store_true", help="Disabled: UAT reset")
    parser.add_argument("--status", action="store_true", help="Inspect UAT database row counts (read-only)")
    parser.add_argument("--source", default=None, help="Disabled: master-data source")
    add_target_arguments(parser, target_help="UAT copy to inspect. All writes are disabled")

    args = parser.parse_args(argv)

    if args.reset or args.init:
        print(f"[REFUSED] {_DISABLED_REASON}", file=sys.stderr)
        return EXIT_REFUSED
    status_uat(Path(args.db) if args.db else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
