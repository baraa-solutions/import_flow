"""Unit tests for scripts/release/pre_upgrade_audit.py."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from scripts.release.pre_upgrade_audit import main, open_readonly_sqlite, run_audit


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _build_fixture_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE alembic_version (version_num TEXT NOT NULL);
            INSERT INTO alembic_version (version_num) VALUES ('d9f1b3c5e7a9');

            CREATE TABLE import_files (
                import_file_id INTEGER PRIMARY KEY,
                acid_number TEXT,
                parent_import_file_id INTEGER,
                is_active INTEGER NOT NULL DEFAULT 1
            );
            -- Family 1 (split child allowed)
            INSERT INTO import_files VALUES (1, '1234567890123456789', NULL, 1);
            INSERT INTO import_files VALUES (2, '1234567890123456789', 1, 1);
            -- Conflicting unrelated root using Arabic-Indic digits
            INSERT INTO import_files VALUES (3, '١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦٧٨٩', NULL, 1);
            -- Placeholder duplicates ignored
            INSERT INTO import_files VALUES (4, 'PENDING', NULL, 1);
            INSERT INTO import_files VALUES (5, 'PENDING', NULL, 1);
            -- Soft-deleted ignored
            INSERT INTO import_files VALUES (6, '1234567890123456789', NULL, 0);

            CREATE TABLE supplier_invoices (
                invoice_id INTEGER PRIMARY KEY,
                wht_subject INTEGER
            );
            INSERT INTO supplier_invoices VALUES (1, 1), (2, NULL);

            CREATE TABLE supplier_refunds (refund_id INTEGER PRIMARY KEY);
            INSERT INTO supplier_refunds VALUES (1);

            CREATE TABLE exchange_rates (
                rate_id INTEGER PRIMARY KEY,
                currency_id INTEGER
            );
            """
        )
        # Insert 511 exchange rate rows including currency_id=44 (AED)
        conn.executemany(
            "INSERT INTO exchange_rates (rate_id, currency_id) VALUES (?, ?)",
            [(i, 44 if i == 44 else 1) for i in range(1, 512)],
        )
        conn.executescript(
            """
            CREATE TABLE suppliers (
                supplier_id INTEGER PRIMARY KEY,
                foreign_exporter_country_code TEXT
            );
            INSERT INTO suppliers VALUES (1, 'CN'), (2, 'DE'), (3, 'EG');

            CREATE TABLE external_service_providers (
                provider_id INTEGER PRIMARY KEY,
                country TEXT
            );
            INSERT INTO external_service_providers VALUES (1, 'UAE'), (2, 'Egypt');
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_open_readonly_sqlite_blocks_writes(tmp_path: Path):
    db_path = tmp_path / "ro_test.db"
    _build_fixture_db(db_path)

    conn = open_readonly_sqlite(db_path)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("INSERT INTO supplier_refunds VALUES (999)")
    finally:
        conn.close()


def test_pre_upgrade_audit_reports_summary_and_never_leaks_secrets(tmp_path: Path, capsys):
    db_path = tmp_path / "copy.db"
    _build_fixture_db(db_path)
    before_hash = _sha256(db_path)

    secret_a = "SUPER_SECRET_KEY_ALPHA_987654321"
    secret_b = "SUPER_SECRET_KEY_BETA_123456789"
    secret_only = "EXCLUSIVE_SECRET_TOKEN_XYZ"
    secret_shared = "IDENTICAL_SHARED_SECRET_000"

    env_a = tmp_path / "app.env"
    env_b = tmp_path / "appdata.env"
    env_a.write_text(
        f"SECRET_KEY={secret_a}\n"
        f"SHARED_KEY={secret_shared}\n"
        f"ONLY_IN_APP={secret_only}\n",
        encoding="utf-8",
    )
    env_b.write_text(
        f"SECRET_KEY={secret_b}\n"
        f"SHARED_KEY={secret_shared}\n"
        f"ONLY_IN_APPDATA=ANOTHER_SECRET_VALUE\n",
        encoding="utf-8",
    )

    report = run_audit(db_path, [env_a, env_b])

    # DB untouched
    assert _sha256(db_path) == before_hash

    assert report["alembic_versions"] == ["d9f1b3c5e7a9"]
    assert report["row_counts"]["import_files"] == 6
    assert report["row_counts"]["supplier_invoices"] == 2
    assert report["row_counts"]["supplier_refunds"] == 1
    assert report["wht_summary"]["supplier_invoices_wht_subject_true"] == 1
    assert report["wht_summary"]["supplier_invoices_wht_subject_null"] == 1
    assert report["exchange_rates_seed"] == {
        "total_rows": 511,
        "matches_seed_511": True,
        "aed_id_44_present": True,
    }
    assert report["foreign_vendors"] == {
        "suppliers_foreign": 2,
        "external_service_providers_foreign": 1,
    }
    assert len(report["duplicate_active_acids"]) == 1
    assert report["duplicate_active_acids"][0]["acid_masked"] == "1234***6789"
    assert report["duplicate_active_acids"][0]["family_count"] == 2
    assert report["duplicate_active_acids"][0]["import_file_ids"] == [1, 2, 3]

    ec = report["env_comparison"]
    assert ec["conflicting_keys"] == ["SECRET_KEY"]
    assert ec["missing_keys_by_file"][str(env_a)] == ["ONLY_IN_APPDATA"]
    assert ec["missing_keys_by_file"][str(env_b)] == ["ONLY_IN_APP"]

    # JSON & text CLI outputs must contain ZERO secret values
    rc_json = main(["--db-path", str(db_path), "--env-files", str(env_a), str(env_b), "--format", "json"])
    assert rc_json == 0
    out_json = capsys.readouterr().out
    parsed = json.loads(out_json)
    assert parsed["env_comparison"]["conflicting_keys"] == ["SECRET_KEY"]

    rc_text = main(["--db-path", str(db_path), "--env-files", str(env_a), str(env_b), "--format", "text"])
    assert rc_text == 0
    out_text = capsys.readouterr().out

    for secret in (secret_a, secret_b, secret_only, secret_shared, "ANOTHER_SECRET_VALUE"):
        assert secret not in out_json
        assert secret not in out_text
        assert secret not in json.dumps(report)

    assert _sha256(db_path) == before_hash
