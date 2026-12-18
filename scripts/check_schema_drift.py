#!/usr/bin/env python3
"""
ImportFlow ERP — Database Schema Drift Checker
Compares SQLAlchemy models (Base.metadata) against the SQLite database schema in read-only mode.
Detects missing tables, missing columns, type mismatches, nullability discrepancies,
missing indexes, missing foreign keys, and pending Alembic migrations.

Usage:
    python scripts/check_schema_drift.py [--db PATH] [--format text|json] [--strict] [--ignore-file PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import logging
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils.db_safety import app_base_dir, default_db_path

ACTIVE_CANONICAL_DB = default_db_path().resolve()
DEFAULT_IGNORE_FILE = REPO_ROOT / "scripts" / "schema_drift_ignore.txt"
logger = logging.getLogger(__name__)
_warned_missing_ignore_paths: set[str] = set()


def resolve_db_path() -> Path:
    """Resolve target DB via DATABASE_PATH when set (non-empty), else canonical default_db_path()."""
    env_db = (os.environ.get("DATABASE_PATH") or "").strip()
    if env_db:
        return Path(env_db).resolve()
    return default_db_path().resolve()

STALE_PATTERNS = [
    r"\buat\b",
    r"\bdev\b",
    r"\btemp\b",
    r"\bclean\b",
    r"\bold\b",
    r"\bbackup\b",
    r"\barchive\b",
]


def stale_path_pattern(db_path: Path) -> Optional[str]:
    # Regex word boundaries treat underscores as letters, unlike filename separators.
    path = str(db_path).lower().replace("_", " ")
    return next((pattern for pattern in STALE_PATTERNS if re.search(pattern, path)), None)


# Standard SQLite system / maintenance tables to ignore when checking DB-only tables
KNOWN_DB_EXTRA_TABLES = {
    "alembic_version",
    "concurrency_conflict_logs",
    "sqlite_sequence",
    "sqlite_stat1",
}


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def normalize_sqlite_affinity(type_str: str) -> str:
    """Map SQL type strings to SQLite's 5 type affinities according to SQLite rules."""
    t = (type_str or "").upper().strip()
    if "INT" in t:
        return "INTEGER"
    if any(k in t for k in ("CHAR", "CLOB", "TEXT", "STRING")):
        return "TEXT"
    if "BLOB" in t or not t:
        return "NONE"
    if any(k in t for k in ("REAL", "FLOA", "DOUB")):
        return "REAL"
    return "NUMERIC"


def register_all_models() -> Any:
    """Import all model modules to ensure Base.metadata is completely populated."""
    from database.database import Base

    # 1. Primary centralized registry
    try:
        import database.models  # noqa: F401
    except Exception as e:
        sys.stderr.write(f"Warning: Failed to import database.models: {e}\n")

    # 2. Comprehensive scan across all modules to catch any decentralized models
    modules_dir = REPO_ROOT / "modules"
    if modules_dir.exists():
        for root, _, files in os.walk(modules_dir):
            for file in files:
                if file.endswith(".py") and ("model" in file):
                    rel_p = Path(root) / file
                    mod_path = str(rel_p.relative_to(REPO_ROOT).with_suffix("")).replace(os.sep, ".")
                    try:
                        importlib.import_module(mod_path)
                    except Exception:
                        pass

    return Base


def get_alembic_status(db_path: Path) -> Tuple[Optional[str], Optional[str], List[Dict[str, str]]]:
    """Retrieve alembic version from DB and compare against Alembic heads in alembic/versions."""
    db_rev = None
    head_rev = None
    pending_migrations: List[Dict[str, str]] = []

    # Read alembic_version from DB
    try:
        uri = f"file:{db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        cur = conn.cursor()
        cur.execute("SELECT version_num FROM alembic_version LIMIT 1")
        row = cur.fetchone()
        if row:
            db_rev = row[0]
        conn.close()
    except Exception:
        db_rev = None

    # Read Alembic heads
    try:
        import alembic.config
        import alembic.script

        ini_path = REPO_ROOT / "alembic.ini"
        if ini_path.exists():
            cfg = alembic.config.Config(str(ini_path))
            script = alembic.script.ScriptDirectory.from_config(cfg)
            heads = script.get_heads()
            if heads:
                head_rev = heads[0]

            if db_rev and head_rev and db_rev != head_rev:
                try:
                    for r in script.iterate_revisions(head_rev, db_rev):
                        pending_migrations.append({
                            "revision": r.revision,
                            "doc": (r.doc or "").strip()
                        })
                except Exception:
                    # If iterate_revisions fails (e.g. divergence), list head
                    pending_migrations.append({
                        "revision": head_rev,
                        "doc": "Pending migration(s) exist to head revision"
                    })
    except Exception as exc:
        sys.stderr.write(f"Warning: Failed to inspect Alembic revisions: {exc}\n")

    return db_rev, head_rev, pending_migrations


def load_ignore_rules(ignore_file_path: Optional[Path]) -> Tuple[Dict[str, Set[str]], List[str]]:
    """
    Loads rules from ignore file.
    Format per line: <category>:<target> # <required explanation comment>
    Categories: missing_table, extra_table, missing_column, extra_column,
                type_mismatch, nullability, missing_index, missing_fk
    """
    ignored_rules: Dict[str, Set[str]] = {
        "missing_table": set(),
        "extra_table": set(),
        "missing_column": set(),
        "extra_column": set(),
        "type_mismatch": set(),
        "nullability": set(),
        "missing_index": set(),
        "missing_fk": set(),
    }
    loaded_comments: List[str] = []

    if not ignore_file_path or not ignore_file_path.exists():
        if ignore_file_path:
            warn_key = str(ignore_file_path)
            if warn_key not in _warned_missing_ignore_paths:
                _warned_missing_ignore_paths.add(warn_key)
                logger.warning(
                    "Schema drift ignore file missing at %s; using empty ignore rules.",
                    ignore_file_path,
                )
        return ignored_rules, loaded_comments

    with open(ignore_file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            if "#" not in line:
                raise ValueError(
                    f"Ignore rule at line {line_num} in {ignore_file_path.name} is missing a mandatory comment (# explanation)."
                )

            rule_part, comment_part = line.split("#", 1)
            rule_part = rule_part.strip()
            comment_part = comment_part.strip()

            if not comment_part:
                raise ValueError(
                    f"Ignore rule at line {line_num} in {ignore_file_path.name} has an empty comment."
                )

            if ":" not in rule_part:
                raise ValueError(
                    f"Invalid ignore rule format at line {line_num}: '{rule_part}'. Expected category:target"
                )

            category, target = rule_part.split(":", 1)
            category = category.strip().lower()
            target = target.strip()

            if category not in ignored_rules:
                raise ValueError(
                    f"Unknown category '{category}' at line {line_num}. Allowed: {list(ignored_rules.keys())}"
                )

            ignored_rules[category].add(target)
            loaded_comments.append(f"{category}:{target} — {comment_part}")

    return ignored_rules, loaded_comments


def check_schema_drift(
    db_path: Optional[Path] = None,
    strict: bool = False,
    ignore_file_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute complete read-only schema comparison between SQLAlchemy models and SQLite DB."""
    if db_path is None:
        db_path = resolve_db_path()
    if not db_path.exists():
        raise FileNotFoundError(f"Database file does not exist: {db_path}")

    # Read-only connect
    uri = f"file:{db_path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=10)
    except Exception as exc:
        raise PermissionError(f"Cannot open database in read-only mode: {exc}") from exc

    cur = conn.cursor()

    # Model metadata
    Base = register_all_models()
    model_tables = Base.metadata.tables

    # DB metadata
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    raw_db_tables = set(r[0] for r in cur.fetchall())

    # Load ignore rules
    ignore_rules, ignore_explanations = load_ignore_rules(ignore_file_path)

    # 1. Compare tables
    tables_in_models = set(model_tables.keys())
    missing_tables = sorted(list(tables_in_models - raw_db_tables))
    extra_tables = sorted(list((raw_db_tables - tables_in_models) - KNOWN_DB_EXTRA_TABLES))

    # Apply ignore rules to tables
    active_missing_tables = [t for t in missing_tables if t not in ignore_rules["missing_table"]]
    ignored_missing_tables = [t for t in missing_tables if t in ignore_rules["missing_table"]]

    active_extra_tables = [t for t in extra_tables if t not in ignore_rules["extra_table"]]
    ignored_extra_tables = [t for t in extra_tables if t in ignore_rules["extra_table"]]

    # 2. Compare columns, types, nullability, indexes, and FKs
    missing_columns = []
    ignored_missing_columns = []
    extra_columns = []
    ignored_extra_columns = []
    type_mismatches = []
    ignored_type_mismatches = []
    nullability_mismatches = []
    ignored_nullability_mismatches = []
    missing_indexes = []
    ignored_missing_indexes = []
    missing_fks = []
    ignored_missing_fks = []

    common_tables = sorted(list(tables_in_models.intersection(raw_db_tables)))

    for tname in common_tables:
        model_tbl = model_tables[tname]
        cur.execute(f"PRAGMA table_info([{tname}])")
        db_cols = {
            r[1]: {
                "cid": r[0],
                "type": r[2],
                "notnull": r[3],
                "dflt_value": r[4],
                "pk": r[5]
            }
            for r in cur.fetchall()
        }

        # A. Columns in model
        for col in model_tbl.columns:
            target_key = f"{tname}.{col.name}"
            if col.name not in db_cols:
                if target_key in ignore_rules["missing_column"]:
                    ignored_missing_columns.append(target_key)
                else:
                    missing_columns.append(target_key)
            else:
                db_c = db_cols[col.name]

                # Type check
                model_type_str = str(col.type).upper()
                db_type_str = str(db_c["type"]).upper()
                model_aff = normalize_sqlite_affinity(model_type_str)
                db_aff = normalize_sqlite_affinity(db_type_str)

                is_type_drift = False
                if strict:
                    is_type_drift = (model_type_str != db_type_str)
                else:
                    is_type_drift = (model_aff != db_aff)

                if is_type_drift:
                    diff_item = {
                        "column": target_key,
                        "model_type": model_type_str,
                        "db_type": db_type_str,
                        "model_affinity": model_aff,
                        "db_affinity": db_aff,
                    }
                    if target_key in ignore_rules["type_mismatch"]:
                        ignored_type_mismatches.append(diff_item)
                    else:
                        type_mismatches.append(diff_item)

                # Nullability check (skip primary keys)
                if not col.primary_key and not db_c["pk"]:
                    # col.nullable: True -> nullable in model
                    # db_c["notnull"]: 1 -> NOT NULL in DB, 0 -> nullable in DB
                    model_is_nullable = bool(col.nullable)
                    db_is_nullable = (db_c["notnull"] == 0)

                    if model_is_nullable != db_is_nullable:
                        diff_item = {
                            "column": target_key,
                            "model_nullable": model_is_nullable,
                            "db_nullable": db_is_nullable,
                            "problem": "Model nullable but DB NOT NULL" if model_is_nullable else "Model NOT NULL but DB nullable"
                        }
                        if target_key in ignore_rules["nullability"]:
                            ignored_nullability_mismatches.append(diff_item)
                        else:
                            nullability_mismatches.append(diff_item)

        # B. Extra columns in DB
        model_col_names = set(col.name for col in model_tbl.columns)
        for cname in db_cols:
            if cname not in model_col_names:
                target_key = f"{tname}.{cname}"
                if target_key in ignore_rules["extra_column"]:
                    ignored_extra_columns.append(target_key)
                else:
                    extra_columns.append(target_key)

        # C. Missing indexes
        cur.execute(f"PRAGMA index_list([{tname}])")
        db_indexes = set(r[1] for r in cur.fetchall())
        for idx in model_tbl.indexes:
            if idx.name and idx.name not in db_indexes:
                target_key = f"{tname}.{idx.name}"
                if target_key in ignore_rules["missing_index"]:
                    ignored_missing_indexes.append(target_key)
                else:
                    missing_indexes.append(target_key)

        # D. Missing Foreign Keys
        cur.execute(f"PRAGMA foreign_key_list([{tname}])")
        db_fks = set((r[2].lower(), r[3].lower()) for r in cur.fetchall())
        for fk in model_tbl.foreign_keys:
            target_table = fk.column.table.name.lower()
            col_name = fk.parent.name.lower()
            if (target_table, col_name) not in db_fks:
                target_key = f"{tname}.{col_name}->{target_table}"
                if target_key in ignore_rules["missing_fk"]:
                    ignored_missing_fks.append(target_key)
                else:
                    missing_fks.append(target_key)

    conn.close()

    # Alembic status
    db_rev, head_rev, pending_migrations = get_alembic_status(db_path)

    # Determine failure conditions:
    # Default (non-strict): missing tables, missing columns, and nullability problems fail.
    # Strict: missing tables, extra tables, missing columns, extra columns, type mismatches,
    # nullability mismatches, missing indexes, missing FKs, or pending Alembic migrations fail.
    has_drift = False
    if strict:
        has_drift = bool(
            active_missing_tables
            or active_extra_tables
            or missing_columns
            or extra_columns
            or type_mismatches
            or nullability_mismatches
            or missing_indexes
            or missing_fks
            or (db_rev != head_rev)
        )
    else:
        has_drift = bool(
            active_missing_tables
            or missing_columns
            or nullability_mismatches
        )

    # Warnings
    warnings = []
    active_db = resolve_db_path()
    is_active = (db_path.resolve() == active_db)
    if not is_active:
        warnings.append(
            f"NON-ACTIVE DATABASE: The checked database '{db_path.name}' is NOT the application's canonical active database ({active_db.name})."
        )

    pattern = stale_path_pattern(db_path)
    if pattern:
        warnings.append(
            f"STALE/ARCHIVE PATTERN: File path matches stale pattern '{pattern}'. Findings may reflect an obsolete schema."
        )

    total_ignored_count = (
        len(ignored_missing_tables)
        + len(ignored_extra_tables)
        + len(ignored_missing_columns)
        + len(ignored_extra_columns)
        + len(ignored_type_mismatches)
        + len(ignored_nullability_mismatches)
        + len(ignored_missing_indexes)
        + len(ignored_missing_fks)
    )

    return {
        "database_path": str(db_path.resolve()),
        "is_active_database": is_active,
        "size_bytes": db_path.stat().st_size,
        "table_count": len(raw_db_tables),
        "alembic_version_db": db_rev or "NONE",
        "alembic_version_head": head_rev or "NONE",
        "pending_migrations": pending_migrations,
        "has_drift": has_drift,
        "strict_mode": strict,
        "warnings": warnings,
        "diffs": {
            "missing_tables": active_missing_tables,
            "extra_tables": active_extra_tables,
            "missing_columns": missing_columns,
            "extra_columns": extra_columns,
            "type_mismatches": type_mismatches,
            "nullability_mismatches": nullability_mismatches,
            "missing_indexes": missing_indexes,
            "missing_foreign_keys": missing_fks,
        },
        "ignored": {
            "count": total_ignored_count,
            "missing_tables": ignored_missing_tables,
            "extra_tables": ignored_extra_tables,
            "missing_columns": ignored_missing_columns,
            "extra_columns": ignored_extra_columns,
            "type_mismatches": ignored_type_mismatches,
            "nullability_mismatches": ignored_nullability_mismatches,
            "missing_indexes": ignored_missing_indexes,
            "missing_foreign_keys": ignored_missing_fks,
            "rules": ignore_explanations,
        }
    }


def format_text_output(report: Dict[str, Any]) -> str:
    lines = []
    diffs = report["diffs"]
    ignored = report["ignored"]

    # 1. Headline verdict
    if report["has_drift"]:
        verdict = (
            f"DRIFT: {len(diffs['missing_columns'])} missing columns, {len(diffs['missing_tables'])} missing tables, "
            f"{len(diffs['nullability_mismatches'])} nullability mismatches "
            f"(db={Path(report['database_path']).name}, rev={report['alembic_version_db']} vs head={report['alembic_version_head']})"
        )
    else:
        ignored_suffix = f" ({ignored['count']} intentional diffs ignored)" if ignored['count'] > 0 else ""
        verdict = f"OK: no drift{ignored_suffix} (db={Path(report['database_path']).name}, rev={report['alembic_version_db']} == head={report['alembic_version_head']})"

    lines.append("=" * 80)
    lines.append(verdict)
    lines.append("=" * 80)

    # 2. Database metadata
    size_mb = report["size_bytes"] / (1024 * 1024)
    lines.append(f"Target Database : {report['database_path']}")
    lines.append(f"File Size       : {size_mb:.2f} MB ({report['size_bytes']:,} bytes)")
    lines.append(f"Table Count     : {report['table_count']}")
    lines.append(f"Alembic Version : DB={report['alembic_version_db']} | Head={report['alembic_version_head']}")
    lines.append(f"Evaluation Mode : {'STRICT (all discrepancies fail)' if report['strict_mode'] else 'STANDARD (missing tables/cols & nullability fail)'}")

    # 3. Warnings
    if report["warnings"]:
        lines.append("")
        lines.append("⚠️  WARNINGS:")
        for w in report["warnings"]:
            lines.append(f"   ! {w}")

    # 4. Pending migrations
    if report["pending_migrations"]:
        lines.append("")
        lines.append(f"⏳ PENDING MIGRATIONS ({len(report['pending_migrations'])}):")
        for m in report["pending_migrations"]:
            lines.append(f"   -> [{m['revision']}] {m['doc']}")

    # 5. Active discrepancies
    lines.append("")
    lines.append("📊 DRIFT BREAKDOWN:")
    lines.append(f"   • Missing tables in DB       : {len(diffs['missing_tables'])}")
    for t in diffs["missing_tables"]:
        lines.append(f"       - {t}")
    lines.append(f"   • Extra tables in DB         : {len(diffs['extra_tables'])}")
    for t in diffs["extra_tables"]:
        lines.append(f"       + {t}")
    lines.append(f"   • Missing columns in DB      : {len(diffs['missing_columns'])}")
    for c in diffs["missing_columns"]:
        lines.append(f"       - {c}")
    lines.append(f"   • Extra columns in DB        : {len(diffs['extra_columns'])}")
    for c in diffs["extra_columns"]:
        lines.append(f"       + {c}")
    lines.append(f"   • Nullability mismatches     : {len(diffs['nullability_mismatches'])}")
    for n in diffs["nullability_mismatches"]:
        lines.append(f"       ! {n['column']}: {n['problem']}")
    lines.append(f"   • Type affinity mismatches   : {len(diffs['type_mismatches'])}")
    for td in diffs["type_mismatches"]:
        lines.append(f"       ! {td['column']}: model={td['model_type']} vs db={td['db_type']}")
    lines.append(f"   • Missing indexes            : {len(diffs['missing_indexes'])}")
    for idx in diffs["missing_indexes"]:
        lines.append(f"       ! {idx}")
    lines.append(f"   • Missing foreign keys       : {len(diffs['missing_foreign_keys'])}")
    for fk in diffs["missing_foreign_keys"]:
        lines.append(f"       ! {fk}")

    # 6. Ignored items section
    if ignored["count"] > 0:
        lines.append("")
        lines.append(f"🛡️  IGNORED ITEMS ({ignored['count']} items exempted via ignore file):")
        for r in ignored["rules"]:
            lines.append(f"   ✓ {r}")

    lines.append("=" * 80)
    return "\n".join(lines)


def _configure_stdio_utf8() -> None:
    """Reconfigure stdout/stderr to UTF-8 so Unicode symbols do not fail under cp1252."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _safe_print(text: str) -> None:
    """Print text safely even if stdout uses a legacy encoding that cannot be reconfigured."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(text.encode(enc, errors="replace").decode(enc, errors="replace"))


def main() -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        description="Check SQLite schema drift against SQLAlchemy models (read-only)."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help=(
            "Path to SQLite database to check "
            f"(default: DATABASE_PATH if set, else canonical active DB '{ACTIVE_CANONICAL_DB}')"
        ),
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: text (human readable) or json (machine readable)"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Enforce strict matching (types, extra tables/columns, indexes, FKs, and pending migrations fail)"
    )
    parser.add_argument(
        "--ignore-file",
        type=Path,
        default=DEFAULT_IGNORE_FILE,
        help="Path to ignore file for documented intentional exceptions"
    )

    args = parser.parse_args()

    # Verify input file before run
    target_db = (args.db if args.db is not None else resolve_db_path()).resolve()
    if not target_db.exists():
        sys.stderr.write(f"ERROR: Database file does not exist: {target_db}\n")
        return 2

    # Safety: measure initial sha256 to guarantee read-only execution
    initial_hash = compute_file_sha256(target_db)

    try:
        report = check_schema_drift(
            db_path=target_db,
            strict=args.strict,
            ignore_file_path=args.ignore_file,
        )
    except Exception as exc:
        sys.stderr.write(f"ERROR: Failed to check schema drift: {exc}\n")
        return 2

    # Safety assertion: database must remain 100% unaltered
    final_hash = compute_file_sha256(target_db)
    if initial_hash != final_hash:
        sys.stderr.write("CRITICAL SAFETY VIOLATION: Database was modified during drift check!\n")
        return 2

    if args.format == "json":
        _safe_print(json.dumps(report, indent=2))
    else:
        _safe_print(format_text_output(report))

    return 1 if report["has_drift"] else 0


if __name__ == "__main__":
    sys.exit(main())
