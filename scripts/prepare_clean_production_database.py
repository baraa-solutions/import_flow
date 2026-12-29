"""Clean production database preparation is disabled pending the sync-policy review.

Keep the Python and CLI entry points so existing callers receive an explicit refusal.
"""
import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.db_script_guard import (  # noqa: E402
    EXIT_REFUSED,
    UnsafeTargetError,
    add_target_arguments,
)

_DISABLED_REASON = (
    "DISABLED: the old table list diverged from modules.production_sync.sync_policy "
    "(EXCLUDE/OPERATIONAL tables). Cleaning and bundle sync are suspended."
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
