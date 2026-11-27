"""
Guard tests for scripts/schema_drift_ignore.txt.
Guards against stale `missing_table:<name>` ignore entries for tables that
already exist in Base.metadata or are created by migrations in the chain to head.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Optional, Set

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def collect_known_tables(project_dir: Optional[Path] = None) -> Set[str]:
    """Collect all tables present in Base.metadata or created by migrations up to head."""
    root = project_dir or REPO_ROOT
    from scripts.check_schema_drift import register_all_models

    base = register_all_models()
    known = set(base.metadata.tables.keys())

    alembic_ini = root / "alembic.ini"
    if alembic_ini.exists():
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        cfg = Config(str(alembic_ini))
        cfg.attributes["configure_logger"] = False
        sd = ScriptDirectory.from_config(cfg)
        for rev in sd.walk_revisions(base="base", head="head"):
            if rev.path and Path(rev.path).exists():
                text = Path(rev.path).read_text(encoding="utf-8-sig", errors="replace")
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        func = getattr(node.func, "attr", "")
                        if func == "create_table":
                            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                                known.add(node.args[0].value)
    return known


def assert_no_stale_missing_table_ignores(
    ignore_file_path: Path,
    project_dir: Optional[Path] = None,
    known_tables: Optional[Set[str]] = None,
) -> None:
    """
    Enforces that the ignore file contains zero missing_table:<name> entries
    for tables that exist in Base.metadata or are created by migrations up to head.
    Raises AssertionError naming the offending entries if any stale ignore is found.
    """
    if not ignore_file_path.exists():
        return

    if known_tables is None:
        known_tables = collect_known_tables(project_dir)

    stale_entries: list[str] = []
    for line in ignore_file_path.read_text(encoding="utf-8", errors="replace").splitlines():
        clean_line = line.split("#")[0].strip()
        if not clean_line or ":" not in clean_line:
            continue
        category, target = clean_line.split(":", 1)
        cat = category.strip().lower()
        tbl = target.strip()
        if cat == "missing_table" and tbl in known_tables:
            stale_entries.append(f"missing_table:{tbl}")

    if stale_entries:
        raise AssertionError(
            f"Stale schema_drift_ignore entry found: {stale_entries}. "
            "These table(s) already exist in Base.metadata or migrations up to head and cannot be ignored as missing_table."
        )


def test_schema_drift_ignore_file_has_no_stale_missing_tables():
    """Real repository scripts/schema_drift_ignore.txt must have 0 stale missing_table entries."""
    ignore_file = REPO_ROOT / "scripts" / "schema_drift_ignore.txt"
    assert_no_stale_missing_table_ignores(ignore_file)


def test_guard_fails_on_stale_missing_table_entry(tmp_path):
    """Guard must fail and name the offending missing_table entry when present."""
    fake_ignore = tmp_path / "schema_drift_ignore.txt"
    fake_ignore.write_text(
        "# Stale ignore test\n"
        "missing_table:refresh_tokens # stale entry test\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match=r"missing_table:refresh_tokens"):
        assert_no_stale_missing_table_ignores(fake_ignore)


def test_guard_passes_on_clean_ignore_file(tmp_path):
    """Guard passes when ignore file contains no stale missing_table entries."""
    fake_ignore = tmp_path / "schema_drift_ignore.txt"
    fake_ignore.write_text(
        "# Clean ignore file\n"
        "nullability:customs_tariffs.requires_decree_43 # allowed exception\n"
        "missing_index:inspection_requests.ix_test # allowed exception\n",
        encoding="utf-8",
    )
    # Must pass without raising
    assert_no_stale_missing_table_ignores(fake_ignore)
