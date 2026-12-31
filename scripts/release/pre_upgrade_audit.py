#!/usr/bin/env python3
"""Read-only production pre-upgrade audit tool.

Inspects a SQLite database copy STRICTLY via ``?mode=ro`` URI mode (never writes,
creates WAL/SHM, or mutates data) and optionally compares two or more ``.env`` files
reporting ONLY key names — NEVER printing any secret value.

Usage:
    python scripts/release/pre_upgrade_audit.py --db-path path/to/copy.db \
        [--env-files app.env appdata.env] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules.common.acid_rules import is_valid_issued_acid, mask_acid, normalize_acid_value
from utils.db_safety import parse_env_file

COUNT_TABLES = (
    "supplier_invoices",
    "supplier_invoice_charges",
    "logistics_service_invoices",
    "clearance_expense_invoices",
    "broker_settlement_receipts",
    "financial_settlement_records",
    "clearance_advance_payments",
    "supplier_refunds",
    "import_files",
    "acid_registration_sessions",
    "exchange_rates",
)


def open_readonly_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open SQLite strictly in read-only URI mode (``?mode=ro``)."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Database file not found: {resolved}")
    posix = resolved.as_posix()
    uri = f"file:{quote(posix, safe='/:')}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _list_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {r[0] for r in rows}


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    return {r[1] for r in rows}


def _safe_count(conn: sqlite3.Connection, tables: set[str], table_name: str, where: str = "") -> Optional[int]:
    if table_name not in tables:
        return None
    clause = f" WHERE {where}" if where else ""
    return int(conn.execute(f'SELECT COUNT(*) FROM "{table_name}"{clause}').fetchone()[0])


def _find_duplicate_active_acids(conn: sqlite3.Connection, tables: set[str]) -> List[Dict[str, Any]]:
    if "import_files" not in tables:
        return []
    cols = _table_columns(conn, "import_files")
    if "acid_number" not in cols:
        return []
    has_active = "is_active" in cols
    has_parent = "parent_import_file_id" in cols
    select_parent = "parent_import_file_id" if has_parent else "NULL"
    where_active = "WHERE is_active = 1" if has_active else ""
    rows = conn.execute(
        f"SELECT import_file_id, acid_number, {select_parent} FROM import_files {where_active}"
    ).fetchall()

    parent_of: Dict[int, Optional[int]] = {}
    acid_buckets: Dict[str, List[int]] = defaultdict(list)
    for fid, acid, parent_id in rows:
        parent_of[int(fid)] = int(parent_id) if parent_id is not None else None
        norm = normalize_acid_value(acid)
        if is_valid_issued_acid(norm):
            acid_buckets[norm].append(int(fid))

    def _root_id(fid: int) -> int:
        seen = {fid}
        cur = fid
        while parent_of.get(cur) in parent_of and parent_of[cur] not in seen:
            cur = parent_of[cur]  # type: ignore[assignment]
            seen.add(cur)
        return cur

    duplicates: List[Dict[str, Any]] = []
    for norm_acid, fids in sorted(acid_buckets.items()):
        families: Dict[int, List[int]] = defaultdict(list)
        for fid in fids:
            families[_root_id(fid)].append(fid)
        if len(families) > 1:
            duplicates.append({
                "acid_masked": mask_acid(norm_acid),
                "family_count": len(families),
                "import_file_ids": sorted(fids),
            })
    return duplicates


def _exchange_rates_seed_status(conn: sqlite3.Connection, tables: set[str]) -> Dict[str, Any]:
    if "exchange_rates" not in tables:
        return {
            "total_rows": None,
            "seed_count_ge_511": None,
            "aed_id_44_present": None,
            "date_range": {"min": None, "max": None},
            "per_currency_counts": {},
        }
    total = int(conn.execute("SELECT COUNT(*) FROM exchange_rates").fetchone()[0])
    cols = _table_columns(conn, "exchange_rates")

    # Date range (informational)
    date_range: Dict[str, Optional[str]] = {"min": None, "max": None}
    if "effective_date" in cols:
        min_d, max_d = conn.execute(
            "SELECT MIN(effective_date), MAX(effective_date) FROM exchange_rates"
        ).fetchone()
        date_range = {
            "min": str(min_d) if min_d is not None else None,
            "max": str(max_d) if max_d is not None else None,
        }

    # Per-currency counts & AED rate_id=44 check joined via currencies
    per_currency_counts: Dict[str, int] = {}
    aed_44: Optional[bool] = None
    has_currencies_join = (
        "currencies" in tables
        and "currency_id" in cols
        and {"currency_id", "currency_code"}.issubset(_table_columns(conn, "currencies"))
    )
    if has_currencies_join:
        rows = conn.execute(
            "SELECT UPPER(c.currency_code), COUNT(*) "
            "FROM exchange_rates er "
            "LEFT JOIN currencies c ON c.currency_id = er.currency_id "
            "GROUP BY UPPER(c.currency_code) "
            "ORDER BY UPPER(c.currency_code)"
        ).fetchall()
        per_currency_counts = {(code or "UNKNOWN"): int(cnt) for code, cnt in rows}
        if "rate_id" in cols:
            aed_row = conn.execute(
                "SELECT 1 FROM exchange_rates er "
                "JOIN currencies c ON c.currency_id = er.currency_id "
                "WHERE er.rate_id = 44 AND UPPER(c.currency_code) = 'AED' "
                "LIMIT 1"
            ).fetchone()
            aed_44 = bool(aed_row)
    elif "currency_code" in cols:
        rows = conn.execute(
            "SELECT UPPER(currency_code), COUNT(*) FROM exchange_rates "
            "GROUP BY UPPER(currency_code) ORDER BY UPPER(currency_code)"
        ).fetchall()
        per_currency_counts = {(code or "UNKNOWN"): int(cnt) for code, cnt in rows}
        if "rate_id" in cols:
            aed_44 = bool(
                conn.execute(
                    "SELECT 1 FROM exchange_rates WHERE rate_id = 44 AND UPPER(currency_code) = 'AED' LIMIT 1"
                ).fetchone()
            )
    elif "currency_id" in cols:
        rows = conn.execute(
            "SELECT currency_id, COUNT(*) FROM exchange_rates "
            "GROUP BY currency_id ORDER BY currency_id"
        ).fetchall()
        per_currency_counts = {str(cid): int(cnt) for cid, cnt in rows}

    return {
        "total_rows": total,
        "seed_count_ge_511": total >= 511,
        "aed_id_44_present": aed_44,
        "date_range": date_range,
        "per_currency_counts": per_currency_counts,
    }


def _foreign_vendor_counts(conn: sqlite3.Connection, tables: set[str]) -> Dict[str, Optional[int]]:
    suppliers_foreign = None
    if "suppliers" in tables:
        cols = _table_columns(conn, "suppliers")
        if "foreign_exporter_country_code" in cols:
            suppliers_foreign = int(
                conn.execute(
                    "SELECT COUNT(*) FROM suppliers "
                    "WHERE foreign_exporter_country_code IS NOT NULL "
                    "AND UPPER(TRIM(foreign_exporter_country_code)) NOT IN ('', 'EG', 'EGY')"
                ).fetchone()[0]
            )
        elif "country_code" in cols:
            suppliers_foreign = int(
                conn.execute(
                    "SELECT COUNT(*) FROM suppliers "
                    "WHERE country_code IS NOT NULL "
                    "AND UPPER(TRIM(country_code)) NOT IN ('', 'EG', 'EGY')"
                ).fetchone()[0]
            )
        else:
            suppliers_foreign = _safe_count(conn, tables, "suppliers")

    providers_foreign = None
    if "external_service_providers" in tables:
        cols = _table_columns(conn, "external_service_providers")
        if "country_code" in cols:
            providers_foreign = int(
                conn.execute(
                    "SELECT COUNT(*) FROM external_service_providers "
                    "WHERE country_code IS NOT NULL "
                    "AND UPPER(TRIM(country_code)) NOT IN ('', 'EG', 'EGY')"
                ).fetchone()[0]
            )
        elif "country" in cols:
            providers_foreign = int(
                conn.execute(
                    "SELECT COUNT(*) FROM external_service_providers "
                    "WHERE country IS NOT NULL "
                    "AND LOWER(TRIM(country)) NOT IN ('', 'egypt', 'eg', 'مصر')"
                ).fetchone()[0]
            )
        else:
            providers_foreign = _safe_count(conn, tables, "external_service_providers")

    return {
        "suppliers_foreign": suppliers_foreign,
        "external_service_providers_foreign": providers_foreign,
    }


def compare_env_files(env_paths: Sequence[Path]) -> Dict[str, Any]:
    """Compare .env files and return ONLY key names — never secret values."""
    missing_files: List[str] = []
    unreadable_files: List[str] = []
    parsed: Dict[str, Dict[str, str]] = {}
    for p in env_paths:
        if not p.is_file():
            missing_files.append(str(p))
            continue
        try:
            parsed[str(p)] = parse_env_file(p)
        except (OSError, UnicodeDecodeError):
            # Never include exception details (UnicodeDecodeError may quote raw secret bytes).
            unreadable_files.append(str(p))

    all_keys = sorted({k for entries in parsed.values() for k in entries})
    conflicting_keys: List[str] = []
    missing_keys_by_file: Dict[str, List[str]] = {}

    if len(parsed) >= 2:
        for key in all_keys:
            present_vals = {entries[key] for entries in parsed.values() if key in entries}
            if len(present_vals) > 1:
                conflicting_keys.append(key)
        for label, entries in parsed.items():
            missing_keys_by_file[label] = [k for k in all_keys if k not in entries]
    else:
        for label in parsed:
            missing_keys_by_file[label] = []

    return {
        "files_checked": list(parsed.keys()),
        "missing_files": missing_files,
        "unreadable_files": unreadable_files,
        "conflicting_keys": conflicting_keys,
        "missing_keys_by_file": missing_keys_by_file,
    }


def run_audit(db_path: Path, env_files: Sequence[Path] = ()) -> Dict[str, Any]:
    conn = open_readonly_sqlite(db_path)
    try:
        tables = _list_tables(conn)
        alembic_versions: List[str] = []
        if "alembic_version" in tables:
            alembic_versions = [
                str(r[0]) for r in conn.execute("SELECT version_num FROM alembic_version").fetchall()
            ]

        row_counts = {t: _safe_count(conn, tables, t) for t in COUNT_TABLES}

        # WHT coverage summary
        wht_counts: Dict[str, Optional[int]] = {}
        if "supplier_invoices" in tables and "wht_subject" in _table_columns(conn, "supplier_invoices"):
            wht_counts["supplier_invoices_wht_subject_true"] = _safe_count(
                conn, tables, "supplier_invoices", "wht_subject = 1"
            )
            wht_counts["supplier_invoices_wht_subject_null"] = _safe_count(
                conn, tables, "supplier_invoices", "wht_subject IS NULL"
            )
        else:
            wht_counts["supplier_invoices_wht_subject_true"] = None
            wht_counts["supplier_invoices_wht_subject_null"] = None

        report: Dict[str, Any] = {
            "db_path": str(db_path),
            "alembic_versions": alembic_versions,
            "row_counts": row_counts,
            "wht_summary": wht_counts,
            "exchange_rates_seed": _exchange_rates_seed_status(conn, tables),
            "duplicate_active_acids": _find_duplicate_active_acids(conn, tables),
            "foreign_vendors": _foreign_vendor_counts(conn, tables),
        }
    finally:
        conn.close()

    if env_files:
        report["env_comparison"] = compare_env_files(env_files)
    return report


def format_text(report: Dict[str, Any]) -> str:
    lines = [
        "=== ImportFlow ERP Pre-Upgrade Audit (READ-ONLY) ===",
        f"Database: {report['db_path']}",
        f"Alembic version(s): {', '.join(report['alembic_versions']) or 'NONE'}",
        "",
        "Row counts:",
    ]
    for tbl, cnt in report["row_counts"].items():
        lines.append(f"  - {tbl}: {cnt if cnt is not None else 'MISSING_TABLE'}")

    er = report["exchange_rates_seed"]
    dr = er.get("date_range") or {}
    lines.append("")
    lines.append(
        f"Exchange rates seed: total={er['total_rows']}, "
        f"seed_count_ge_511={er['seed_count_ge_511']}, "
        f"aed_id_44_present={er['aed_id_44_present']}, "
        f"date_range={dr.get('min')}..{dr.get('max')}, "
        f"currencies={len(er.get('per_currency_counts') or {})}"
    )

    fv = report["foreign_vendors"]
    lines.append(
        f"Foreign vendors: suppliers={fv['suppliers_foreign']}, "
        f"external_service_providers={fv['external_service_providers_foreign']}"
    )

    dups = report["duplicate_active_acids"]
    lines.append(f"Duplicate active ACID families: {len(dups)}")
    for d in dups:
        lines.append(
            f"  - {d['acid_masked']} (families={d['family_count']}, ids={d['import_file_ids']})"
        )

    if "env_comparison" in report:
        ec = report["env_comparison"]
        lines.append("")
        lines.append(".env comparison (KEY NAMES ONLY — NO VALUES):")
        if ec["missing_files"]:
            lines.append(f"  Missing files: {', '.join(ec['missing_files'])}")
        if ec.get("unreadable_files"):
            lines.append(f"  Unreadable files: {', '.join(ec['unreadable_files'])}")
        lines.append(f"  Conflicting keys: {', '.join(ec['conflicting_keys']) or 'NONE'}")
        for label, keys in ec["missing_keys_by_file"].items():
            lines.append(f"  Missing in {label}: {', '.join(keys) or 'NONE'}")

    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only pre-upgrade audit for ImportFlow ERP.")
    parser.add_argument("--db-path", required=True, help="Path to a COPY of the SQLite database.")
    parser.add_argument("--env-files", nargs="*", default=[], help="Optional .env files to compare (key names only).")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    args = parser.parse_args(argv)

    env_paths = [Path(p) for p in args.env_files]
    report = run_audit(Path(args.db_path), env_paths)
    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
