"""Clean production database preparation is disabled pending the sync-policy review.

Keep the Python and CLI entry points so existing callers receive an explicit refusal.
"""
import argparse
import sys
from pathlib import Path
from typing import FrozenSet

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
)

# Derived strictly from modules.production_sync.sync_policy (Single Source of Truth).
PRESERVED_TABLES: FrozenSet[str] = get_preserved_master_tables()
EXCLUDED_TABLES: FrozenSet[str] = get_excluded_tables()
OPERATIONAL_TABLES: FrozenSet[str] = get_operational_tables()

_DISABLED_REASON = (
    "DISABLED: cleaning and bundle sync remain suspended until owner approval and full "
    "policy-preservation, backup, and restore verification. Table lists are now derived "
    "from modules.production_sync.sync_policy."
)


def prepare_clean_production_db(
    db_path=None,
    *,
    confirm: bool = False,
    backups_dir=None,
    sync_targets=(),
):
    raise UnsafeTargetError(_DISABLED_REASON)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=_DISABLED_REASON)
    add_target_arguments(parser, target_help="Disabled: target SQLite database")
    parser.add_argument(
        "--confirm-live", dest="confirm", action="store_true",
        help="Disabled: confirmation cannot enable cleaning",
    )
    parser.add_argument(
        "--sync-target", dest="sync_targets", action="append", default=[], metavar="PATH",
        help="Disabled: bundle synchronization",
    )
    parser.parse_args(argv)
    print(f"[REFUSED] {_DISABLED_REASON}", file=sys.stderr)
    return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
