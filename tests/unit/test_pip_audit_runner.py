"""Unit and negative tests for strict pip-audit JSON parsing and exception matching."""
from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from scripts.ci.run_pip_audit import (
    AuditException,
    AuditFinding,
    evaluate_audit_findings,
    execute_pip_audit,
    find_matching_exception,
    format_audit_summary,
    load_active_exceptions,
    parse_exceptions,
    parse_pip_audit_json,
)


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _audit_json(deps: list[dict]) -> str:
    return json.dumps({"dependencies": deps, "fixes": []})


def _pillow_entry(**overrides) -> dict:
    entry = {
        "id": "CVE-2026-137940",
        "package": "pillow",
        "version": "13.0.0",
        "reason": "Temporary upstream wait",
        "expires_at": "2027-01-31",
    }
    entry.update(overrides)
    return entry


def test_parse_exceptions_returns_empty_when_file_missing(tmp_path):
    active, expired, errors = parse_exceptions(tmp_path / "missing.json")
    assert active == []
    assert expired == []
    assert errors == []
    assert load_active_exceptions(tmp_path / "missing.json") == []


def test_parse_exceptions_filters_expired_and_keeps_active(tmp_path):
    f = _write_json(
        tmp_path / "exceptions.json",
        {
            "exceptions": [
                _pillow_entry(id="CVE-2020-0001", package="old-pkg", expires_at="2020-01-01"),
                _pillow_entry(id="CVE-2099-9999", package="future-pkg", expires_at="2099-12-31"),
            ]
        },
    )
    active, expired, errors = parse_exceptions(f, today=date(2026, 12, 23))
    assert errors == []
    assert [e.id for e in active] == ["CVE-2099-9999"]
    assert [e.id for e in expired] == ["CVE-2020-0001"]
    assert load_active_exceptions(f, today=date(2026, 12, 23)) == active


def test_exception_expiry_boundary_exact_date(tmp_path):
    f = _write_json(tmp_path / "exceptions.json", {"exceptions": [_pillow_entry()]})

    active_day, expired_day, err_day = parse_exceptions(f, today=date(2027, 1, 31))
    assert err_day == []
    assert len(active_day) == 1 and not expired_day

    active_after, expired_after, err_after = parse_exceptions(f, today=date(2027, 2, 1))
    assert err_after == []
    assert not active_after and len(expired_after) == 1


@pytest.mark.parametrize(
    "missing_field",
    ["id", "package", "version", "reason", "expires_at"],
)
def test_parse_exceptions_fails_on_missing_required_field(tmp_path, missing_field):
    entry = _pillow_entry()
    del entry[missing_field]
    f = _write_json(tmp_path / "exceptions.json", {"exceptions": [entry]})
    active, _, errors = parse_exceptions(f)
    assert active == []
    assert any(missing_field in err for err in errors)
    with pytest.raises(ValueError):
        load_active_exceptions(f)


@pytest.mark.parametrize("bad_date", ["2027/01/31", "2027-02-30", "31-01-2027", "not-a-date"])
def test_parse_exceptions_fails_on_invalid_date(tmp_path, bad_date):
    f = _write_json(tmp_path / "exceptions.json", {"exceptions": [_pillow_entry(expires_at=bad_date)]})
    active, _, errors = parse_exceptions(f)
    assert active == []
    assert len(errors) == 1


def test_parse_exceptions_fails_on_malformed_json_and_schema(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    _, _, errors = parse_exceptions(bad_json)
    assert errors

    wrong_root = _write_json(tmp_path / "wrong_root.json", ["not", "an", "object"])
    _, _, errors = parse_exceptions(wrong_root)
    assert errors

    wrong_list = _write_json(tmp_path / "wrong_list.json", {"exceptions": {}})
    _, _, errors = parse_exceptions(wrong_list)
    assert errors


def test_match_exception_exact_and_alias_and_pep503_normalization():
    exc = AuditException(
        id="CVE-2026-137940",
        package="My_Sample.Pkg",
        version="13.0.0",
        reason="ok",
        expires_at="2027-01-31",
    )
    direct = AuditFinding(package="my-sample-pkg", version="13.0.0", vuln_id="CVE-2026-137940")
    via_alias = AuditFinding(
        package="MY_SAMPLE_PKG",
        version="13.0.0",
        vuln_id="GHSA-rr9w-vmjp-9cg9",
        aliases=("PYSEC-2026-1", "cve-2026-137940"),
    )
    assert find_matching_exception(direct, [exc]) == exc
    assert find_matching_exception(via_alias, [exc]) == exc


def test_match_exception_rejects_version_package_or_id_mismatch():
    exc = AuditException(
        id="CVE-2026-137940",
        package="pillow",
        version="13.0.0",
        reason="ok",
        expires_at="2027-01-31",
    )
    assert find_matching_exception(
        AuditFinding(package="pillow", version="12.9.0", vuln_id="CVE-2026-137940"),
        [exc],
    ) is None
    assert find_matching_exception(
        AuditFinding(package="pillow", version="99.99.99", vuln_id="CVE-2026-137940"),
        [exc],
    ) is None
    assert find_matching_exception(
        AuditFinding(package="other-pkg", version="13.0.0", vuln_id="CVE-2026-137940"),
        [exc],
    ) is None
    assert find_matching_exception(
        AuditFinding(package="pillow", version="13.0.0", vuln_id="CVE-2026-999999"),
        [exc],
    ) is None


def test_evaluate_audit_findings_counts_and_second_vuln_on_same_package():
    exc = AuditException(
        id="CVE-2026-137940",
        package="pillow",
        version="13.0.0",
        reason="ok",
        expires_at="2027-01-31",
    )
    findings = [
        AuditFinding(
            package="pillow",
            version="13.0.0",
            vuln_id="GHSA-rr9w-vmjp-9cg9",
            aliases=("CVE-2026-137940",),
        ),
        AuditFinding(
            package="pillow",
            version="13.0.0",
            vuln_id="CVE-2026-999999",
            fix_versions=("13.1.0",),
        ),
    ]
    res = evaluate_audit_findings(findings, [exc])
    assert not res.ok
    assert res.exit_code == 1
    assert (res.discovered_count, res.exempted_count, res.remaining_count) == (2, 1, 1)
    summary = format_audit_summary(res)
    assert "discovered=2, exempted=1, remaining=1" in summary
    assert "EXEMPTED: pillow==13.0.0 GHSA-rr9w-vmjp-9cg9" in summary
    assert "UNEXEMPTED: pillow==13.0.0 CVE-2026-999999" in summary


def test_execute_pip_audit_uses_json_without_ignore_vuln_flag(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("pillow==13.0.0\n", encoding="utf-8")
    exc_file = _write_json(tmp_path / "exceptions.json", {"exceptions": [_pillow_entry()]})
    seen_cmd: list[str] = []

    def fake_runner(cmd, **kwargs):
        seen_cmd.extend(cmd)
        return MagicMock(
            returncode=1,
            stdout=_audit_json(
                [
                    {
                        "name": "pillow",
                        "version": "13.0.0",
                        "vulns": [
                            {
                                "id": "GHSA-rr9w-vmjp-9cg9",
                                "aliases": ["CVE-2026-137940"],
                                "fix_versions": [],
                            }
                        ],
                    }
                ]
            ),
            stderr="",
        )

    res = execute_pip_audit(req, exc_file, runner=fake_runner, today=date(2026, 12, 23))
    assert "--format" in seen_cmd and "json" in seen_cmd
    assert "--strict" in seen_cmd and "--ignore-vuln" not in seen_cmd
    assert seen_cmd[seen_cmd.index("--aliases") + 1] == "on"
    assert json.loads(res.raw_report.read_text(encoding="utf-8"))["dependencies"][0]["vulns"][0]["id"] == "GHSA-rr9w-vmjp-9cg9"
    assert res.ok and res.exit_code == 0
    assert (res.discovered_count, res.exempted_count, res.remaining_count) == (1, 1, 0)


def test_execute_pip_audit_fails_on_expired_exception(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("pillow==13.0.0\n", encoding="utf-8")
    exc_file = _write_json(tmp_path / "exceptions.json", {"exceptions": [_pillow_entry()]})

    def fake_runner(cmd, **kwargs):
        return MagicMock(
            returncode=1,
            stdout=_audit_json(
                [
                    {
                        "name": "pillow",
                        "version": "13.0.0",
                        "vulns": [{"id": "CVE-2026-137940", "aliases": []}],
                    }
                ]
            ),
            stderr="",
        )

    res = execute_pip_audit(req, exc_file, runner=fake_runner, today=date(2027, 2, 1))
    assert not res.ok and res.exit_code == 2
    assert "Expired exception" in res.errors[0]
    assert (res.discovered_count, res.exempted_count, res.remaining_count) == (1, 0, 1)


def test_execute_pip_audit_fails_on_corrupted_report_or_runner_error(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("pillow==13.0.0\n", encoding="utf-8")
    exc_file = _write_json(tmp_path / "exceptions.json", {"exceptions": []})

    for stdout in ["", "No known vulnerabilities found", "{}", '{"dependencies": "bad"}']:
        res = execute_pip_audit(
            req,
            exc_file,
            runner=lambda cmd, _s=stdout, **kw: MagicMock(returncode=0, stdout=_s, stderr=""),
        )
        assert not res.ok and res.exit_code == 2
        assert any("Corrupted pip-audit JSON report" in e for e in res.errors)

    bad_exit = execute_pip_audit(
        req,
        exc_file,
        runner=lambda cmd, **kw: MagicMock(returncode=2, stdout="", stderr="network error"),
    )
    assert not bad_exit.ok and bad_exit.exit_code == 2
    assert any("exit code 2" in e for e in bad_exit.errors)

    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=180)

    timed_out = execute_pip_audit(req, exc_file, runner=boom)
    assert not timed_out.ok and timed_out.exit_code == 2
    assert any("execution failed" in e for e in timed_out.errors)


def test_execute_pip_audit_fails_on_invalid_exception_before_running_audit(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("pillow==13.0.0\n", encoding="utf-8")
    bad_exc = _pillow_entry()
    del bad_exc["version"]
    exc_file = _write_json(tmp_path / "exceptions.json", {"exceptions": [bad_exc]})
    called = False

    def should_not_run(cmd, **kw):
        nonlocal called
        called = True
        return MagicMock(returncode=0, stdout=_audit_json([]), stderr="")

    res = execute_pip_audit(req, exc_file, runner=should_not_run)
    assert not called
    assert not res.ok and res.exit_code == 2
    assert any("version" in e for e in res.errors)


def test_parse_pip_audit_json_rejects_skipped_dep_and_missing_version_on_vuln():
    skipped = _audit_json([{"name": "local-pkg", "skip_reason": "not on PyPI"}])
    with pytest.raises(ValueError, match="skipped"):
        parse_pip_audit_json(skipped)

    missing_ver = _audit_json([{"name": "pillow", "vulns": [{"id": "CVE-2026-137940"}]}])
    with pytest.raises(ValueError, match="missing valid 'version'"):
        parse_pip_audit_json(missing_ver)

@pytest.mark.parametrize("field,value", [
    ("version", "*"), ("version", ">=13.0.0"), ("id", "CVE-*"),
    ("package", "pillow*"), ("reason", "   "), ("expires_at", 20270131),
])
def test_reject_invalid_or_broad_exception(tmp_path, field, value):
    entry = _pillow_entry(**{field: value})
    registry = _write_json(tmp_path / "exceptions.json", {"exceptions": [entry]})
    with pytest.raises(ValueError):
        load_active_exceptions(registry)


def test_malformed_entry_alongside_valid_one_blocks_whole_registry(tmp_path):
    registry = _write_json(tmp_path / "exceptions.json", {
        "exceptions": [_pillow_entry(), {"id": "MALFORMED-ENTRY"}],
    })
    with pytest.raises(ValueError):
        load_active_exceptions(registry)
