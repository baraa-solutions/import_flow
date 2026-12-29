"""Inspect an offline UAT copy. Creation and reset are disabled pending the sync-policy review.

    python scripts/prepare_uat_environment.py --status --db <offline-uat-copy>
"""
import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import FrozenSet, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from modules.production_sync.sync_policy import (  # noqa: E402
    get_excluded_tables,
    get_operational_tables,
    get_preserved_master_tables,
)
from scripts.db_script_guard import (  # noqa: E402
    EXIT_REFUSED,
    UnsafeTargetError,
    add_target_arguments,
    is_live_db,
)

_DISABLED_REASON = (
    "DISABLED: UAT creation and reset remain suspended until owner approval and full "
    "policy-preservation, backup, and restore verification. Table lists are now derived "
    "from modules.production_sync.sync_policy."
)

# Keep the conventional names for callers that import them.
PROD_DB = ROOT_DIR / "sorour_logistics.db"
UAT_DB = ROOT_DIR / "sorour_logistics_uat.db"

# Derived strictly from modules.production_sync.sync_policy (Single Source of Truth).
PRESERVED_TABLES: FrozenSet[str] = get_preserved_master_tables()
EXCLUDED_TABLES: FrozenSet[str] = get_excluded_tables()
OPERATIONAL_TABLES: FrozenSet[str] = get_operational_tables()
# Compatibility alias derived from sync_policy (never a hardcoded list).
MASTER_DATA_TABLES: FrozenSet[str] = PRESERVED_TABLES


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
    if is_live_db(uat_path):
        print("[STATUS] Refusing to inspect a configured application database. Use an offline copy.")
        return False
    if not uat_path.is_file():
        print(f"[STATUS] UAT Database ({uat_path.name}) DOES NOT EXIST.")
        return False

    uat_path = uat_path.resolve()
    # mode=ro alone can still create -wal/-shm. Immutable reads ignore pending
    # changes, so refuse a copy with sidecars instead of reporting stale data.
    if any(os.path.lexists(f"{uat_path}{suffix}") for suffix in ("-wal", "-shm", "-journal")):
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
    print(" Operational Tables (all checked, displaying up to 8):")
    clean = True
    operational_tables = [t for t in existing_tables if t in OPERATIONAL_TABLES]
    excluded_tables = [t for t in existing_tables if t in EXCLUDED_TABLES]
    unclassified_tables = [
        t for t in existing_tables
        if t != "sqlite_sequence"
        and t not in OPERATIONAL_TABLES
        and t not in PRESERVED_TABLES
        and t not in EXCLUDED_TABLES
    ]
    for index, t in enumerate(operational_tables):
        quoted = t.replace('"', '""')
        cnt = cursor.execute(f'SELECT COUNT(*) FROM "{quoted}"').fetchone()[0]
        status_str = "[CLEAN]" if cnt == 0 else f"[DATA PRESENT: {cnt}]"
        if cnt > 0:
            clean = False
        if index < 8:
            print(f"  {status_str:<20} {t:<30}: {cnt} rows")
    if len(operational_tables) > 8:
        print(f"  [CHECKED] {len(operational_tables)} operational tables, clean={clean}")
    if excluded_tables:
        print(
            f"  [EXCLUDED]           {len(excluded_tables)} table(s) excluded by sync_policy: "
            f"{', '.join(sorted(excluded_tables)[:8])}"
        )
    if unclassified_tables:
        clean = False
        print(
            f"  [UNCLASSIFIED]       {len(unclassified_tables)} table(s) not in sync_policy: "
            f"{', '.join(sorted(unclassified_tables)[:8])}"
        )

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

    if args.reset or args.init or not args.status or args.source or args.confirm or args.backups_dir:
        print(f"[REFUSED] {_DISABLED_REASON}", file=sys.stderr)
        return EXIT_REFUSED
    status_uat(Path(args.db) if args.db else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
