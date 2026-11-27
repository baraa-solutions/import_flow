import json
import tempfile
from pathlib import Path
from scripts.ci.run_pip_audit import load_active_exceptions


def test_load_active_exceptions_returns_empty_when_file_missing():
    with tempfile.TemporaryDirectory() as tmp:
        missing = Path(tmp) / "missing.json"
        assert load_active_exceptions(missing) == []


def test_load_active_exceptions_filters_expired_and_keeps_active():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "exceptions.json"
        data = {
            "exceptions": [
                {
                    "id": "CVE-2020-0001",
                    "package": "old-pkg",
                    "reason": "Expired exemption",
                    "expires_at": "2020-01-01",
                },
                {
                    "id": "CVE-2099-9999",
                    "package": "future-pkg",
                    "reason": "Active exemption for testing",
                    "expires_at": "2099-12-31",
                },
                {
                    "id": "MALFORMED-ENTRY",
                    # missing reason and expires_at
                },
            ]
        }
        f.write_text(json.dumps(data), encoding="utf-8")
        active = load_active_exceptions(f)
        assert "CVE-2099-9999" in active
        assert "CVE-2020-0001" not in active
        assert "MALFORMED-ENTRY" not in active
