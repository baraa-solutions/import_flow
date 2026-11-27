r"""
Hermetic unit tests for scripts/ci/gate_checks/secrets.py (no network, temp files & mocks only).

Verifies:
1. Exact search order: PATH -> GITLEAKS_PATH -> tools/gitleaks/gitleaks.exe -> %LOCALAPPDATA%\sorour_gate_tools\gitleaks\v8.18.4\gitleaks.exe
2. Valid binary resolution across each of the 4 sources individually
3. Wrong SHA-256 rejection across every source
4. Wrong version (or version check failure) rejection across every source
5. Missing valid binary produces explicit FAIL with all searched paths + one-time install command
6. Rejected candidate followed by a valid candidate falls back cleanly AND records every rejected candidate and reason
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts.ci.gate_checks.base import Status
from scripts.ci.gate_checks.secrets import (
    GITLEAKS_PINNED_VERSION,
    check_secrets,
    resolve_gitleaks_binary,
    shared_cache_gitleaks_path,
)


VALID_CONTENT = b"verified-gitleaks-binary-payload-v8.18.4"
VALID_SHA256 = hashlib.sha256(VALID_CONTENT).hexdigest().lower()
BAD_CONTENT = b"tampered-or-wrong-gitleaks-payload"


def _write_bin(path: Path, content: bytes = VALID_CONTENT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _make_project(tmp_path: Path) -> Path:
    proj = tmp_path / "proj"
    (proj / "modules").mkdir(parents=True)
    (proj / "modules" / "sample.py").write_text("x = 1\n", encoding="utf-8")
    return proj


def _runner_factory(version_map: dict[str, tuple[int, str]] | None = None, detect_rc: int = 0):
    calls: list[list[str]] = []

    def _runner(cmd, **kwargs):
        calls.append(list(cmd))
        bin_str = cmd[0]
        if len(cmd) >= 2 and cmd[1] == "version":
            rc, out = (version_map or {}).get(bin_str, (0, GITLEAKS_PINNED_VERSION))
            return MagicMock(returncode=rc, stdout=out, stderr="")
        return MagicMock(returncode=detect_rc, stdout="No leaks found", stderr="")

    return _runner, calls


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    with patch("scripts.ci.gate_checks.secrets.GITLEAKS_BINARY_SHA256", {"windows_x64": VALID_SHA256}):
        yield


@pytest.mark.parametrize("source_kind", ["PATH", "GITLEAKS_PATH", "tools", "shared_cache"])
def test_valid_binary_in_each_of_four_sources(tmp_path, monkeypatch, source_kind):
    proj = _make_project(tmp_path)
    runner, calls = _runner_factory()
    which_return = None

    if source_kind == "PATH":
        target = _write_bin(tmp_path / "bin_path" / "gitleaks.exe")
        which_return = str(target)
        expected_source = "PATH"
    elif source_kind == "GITLEAKS_PATH":
        target = _write_bin(tmp_path / "env_bin" / "gitleaks.exe")
        monkeypatch.setenv("GITLEAKS_PATH", str(target))
        expected_source = "GITLEAKS_PATH"
    elif source_kind == "tools":
        target = _write_bin(proj / "tools" / "gitleaks" / "gitleaks.exe")
        expected_source = "tools/gitleaks"
    else:
        target = _write_bin(shared_cache_gitleaks_path())
        expected_source = "shared_cache"

    with patch("shutil.which", return_value=which_return):
        res = check_secrets(proj, "backend", runner=runner)

    assert res.status == Status.PASS
    assert f"via {expected_source}" in res.details
    assert f"v{GITLEAKS_PINNED_VERSION}" in res.details
    assert calls[0] == [str(target), "version"]
    assert calls[1][:2] == [str(target), "detect"]


def test_exact_resolution_priority_order(tmp_path, monkeypatch):
    """Order must be strictly PATH -> GITLEAKS_PATH -> tools/gitleaks -> shared_cache."""
    proj = _make_project(tmp_path)
    p_path = _write_bin(tmp_path / "p1" / "gitleaks.exe")
    p_env = _write_bin(tmp_path / "p2" / "gitleaks.exe")
    p_tools = _write_bin(proj / "tools" / "gitleaks" / "gitleaks.exe")
    p_cache = _write_bin(shared_cache_gitleaks_path())

    runner, _ = _runner_factory()
    monkeypatch.setenv("GITLEAKS_PATH", str(p_env))

    with patch("shutil.which", return_value=str(p_path)):
        b1, err1, meta1 = resolve_gitleaks_binary(proj, runner=runner)
        assert (b1, err1, meta1["source"]) == (str(p_path), None, "PATH")

    with patch("shutil.which", return_value=None):
        b2, err2, meta2 = resolve_gitleaks_binary(proj, runner=runner)
        assert (b2, err2, meta2["source"]) == (str(p_env), None, "GITLEAKS_PATH")

        monkeypatch.delenv("GITLEAKS_PATH")
        b3, err3, meta3 = resolve_gitleaks_binary(proj, runner=runner)
        assert (b3, err3, meta3["source"]) == (str(p_tools), None, "tools/gitleaks")

        p_tools.unlink()
        b4, err4, meta4 = resolve_gitleaks_binary(proj, runner=runner)
        assert (b4, err4, meta4["source"]) == (str(p_cache), None, "shared_cache")


@pytest.mark.parametrize("source_kind", ["PATH", "GITLEAKS_PATH", "tools", "shared_cache"])
def test_wrong_sha256_rejected_for_every_source(tmp_path, monkeypatch, source_kind):
    proj = _make_project(tmp_path)
    runner, calls = _runner_factory()
    which_return = None

    if source_kind == "PATH":
        target = _write_bin(tmp_path / "bad_path" / "gitleaks.exe", BAD_CONTENT)
        which_return = str(target)
    elif source_kind == "GITLEAKS_PATH":
        target = _write_bin(tmp_path / "bad_env" / "gitleaks.exe", BAD_CONTENT)
        monkeypatch.setenv("GITLEAKS_PATH", str(target))
    elif source_kind == "tools":
        target = _write_bin(proj / "tools" / "gitleaks" / "gitleaks.exe", BAD_CONTENT)
    else:
        target = _write_bin(shared_cache_gitleaks_path(), BAD_CONTENT)

    with patch("shutil.which", return_value=which_return):
        res = check_secrets(proj, "backend", runner=runner)

    assert res.status == Status.FAIL
    assert "SHA-256 mismatch" in res.details
    assert str(target) in res.details
    assert calls == []  # Bad SHA must not even invoke subprocess


@pytest.mark.parametrize(
    "reported_rc,reported_version",
    [
        (0, "v8.21.2"),
        (0, "8.18.40"),
        (0, ""),
        (1, "unknown error"),
    ],
)
def test_wrong_version_rejected(tmp_path, monkeypatch, reported_rc, reported_version):
    proj = _make_project(tmp_path)
    cache_bin = _write_bin(shared_cache_gitleaks_path(), VALID_CONTENT)
    runner, calls = _runner_factory({str(cache_bin): (reported_rc, reported_version)})

    with patch("shutil.which", return_value=None):
        res = check_secrets(proj, "backend", runner=runner)

    assert res.status == Status.FAIL
    assert "version" in res.details.lower()
    assert str(cache_bin) in res.details
    assert len(calls) == 1 and calls[0][1] == "version"  # Never ran `detect`


def test_no_valid_source_fails_explicitly_with_all_paths_and_install_cmd(tmp_path):
    proj = _make_project(tmp_path)
    expected_cache = shared_cache_gitleaks_path()

    with patch("shutil.which", return_value=None):
        res = check_secrets(proj, "backend")

    assert res.status == Status.FAIL
    assert res.exit_code == 127
    assert "PATH" in res.details
    assert "GITLEAKS_PATH" in res.details
    assert "tools" in res.details and "gitleaks.exe" in res.details
    assert str(expected_cache) in res.details
    assert f"v{GITLEAKS_PINNED_VERSION}" in res.details
    assert VALID_SHA256 in res.details
    assert "Invoke-WebRequest" in res.details
    assert "Get-FileHash" in res.details


def test_rejected_candidates_followed_by_valid_fallback_records_reasons(tmp_path, monkeypatch):
    """Rejected PATH (bad SHA) and GITLEAKS_PATH (wrong version) fall back to shared_cache and record rejections."""
    proj = _make_project(tmp_path)
    bad_sha_path = _write_bin(tmp_path / "bad_sha" / "gitleaks.exe", BAD_CONTENT)
    bad_ver_env = _write_bin(tmp_path / "bad_ver" / "gitleaks.exe", VALID_CONTENT)
    good_cache = _write_bin(shared_cache_gitleaks_path(), VALID_CONTENT)

    monkeypatch.setenv("GITLEAKS_PATH", str(bad_ver_env))
    runner, calls = _runner_factory(
        {
            str(bad_ver_env): (0, "8.21.2"),
            str(good_cache): (0, "v8.18.4"),
        }
    )

    with patch("shutil.which", return_value=str(bad_sha_path)):
        res = check_secrets(proj, "backend", runner=runner)

    assert res.status == Status.PASS
    assert "via shared_cache" in res.details
    assert "Rejected candidate(s):" in res.details
    assert "PATH" in res.details and "SHA-256 mismatch" in res.details
    assert "GITLEAKS_PATH" in res.details and "version mismatch" in res.details
    assert str(bad_sha_path) in res.details
    assert str(bad_ver_env) in res.details
    assert [c[0] for c in calls] == [str(bad_ver_env), str(good_cache), str(good_cache)]


def test_missing_gitleaks_path_env_is_recorded_and_falls_back(tmp_path, monkeypatch):
    proj = _make_project(tmp_path)
    missing_env = tmp_path / "does_not_exist" / "gitleaks.exe"
    good_cache = _write_bin(shared_cache_gitleaks_path(), VALID_CONTENT)
    monkeypatch.setenv("GITLEAKS_PATH", str(missing_env))
    runner, _ = _runner_factory({str(good_cache): (0, "8.18.4")})

    with patch("shutil.which", return_value=None):
        res = check_secrets(proj, "backend", runner=runner)

    assert res.status == Status.PASS
    assert "Rejected candidate(s):" in res.details
    assert "GITLEAKS_PATH" in res.details
    assert "file does not exist" in res.details
