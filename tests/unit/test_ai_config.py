"""Offline regression checks for the assistant instructions and local hooks."""
import importlib.util
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_script(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


config = load_script(".agents/scripts/check_ai_config.py")
boot = load_script(".claude/hooks/boot_gate.py")
smoke = load_script(".claude/hooks/smoke_import.py")
ci = load_script(".claude/skills/ci-status/ci_status.py")


def test_repository_assistant_config():
    assert config.check(ROOT) == []


def test_config_reports_bad_yaml_broken_link_and_skill_drift(tmp_path):
    for name in config.ENTRY_POINTS:
        shutil.copyfile(ROOT / name, tmp_path / name)
    for name in (".agents", ".claude"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns(".cache", "__pycache__"))
    for name in ("README_DATABASES.md", "plans/ai-config-audit.md", "UPDATE_DISTRIBUTION_RUNBOOK.md"):
        target = tmp_path / "docs" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    assert config.check(tmp_path) == []
    (tmp_path / ".claude/agents/debugger.md").write_text("---\nname: [\n---\n", encoding="utf-8")
    with (tmp_path / ".agents/skills/history-logger/SKILL.md").open("a", encoding="utf-8") as file:
        file.write("\n[broken](missing.md)\n")
    errors = config.check(tmp_path)
    for expected in ("invalid frontmatter", "invalid local reference", "Skill copies differ"):
        assert any(expected in error for error in errors)


@pytest.mark.parametrize("hook", [boot, smoke])
@pytest.mark.parametrize("outcome, expected", [("success", 0), ("timeout", 2), ("error", 2)])
def test_hooks_check_isolated_process(hook, outcome, expected, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///other.db")
    cache = tmp_path / "boot_ok"
    monkeypatch.setattr(boot, "CACHE_FILE", cache)
    monkeypatch.setattr(boot, "backend_fingerprint", lambda: "changed")
    payload = {"tool_input": {"file_path": str(ROOT / "main.py")}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    def run(args, **options):
        env = options["env"]
        db = Path(env["DATABASE_PATH"])
        assert env["DATABASE_URL"] == f"sqlite:///{db.as_posix()}"
        assert db.parent.is_dir() and db.parent != ROOT
        assert options["encoding"] == env["PYTHONIOENCODING"] == "utf-8"
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(args, 1)
        return subprocess.CompletedProcess(args, int(outcome == "error"), stderr="تعذر الاستيراد")

    monkeypatch.setattr(subprocess, "run", run)
    assert hook.main() == expected
    assert cache.exists() == (hook is boot and outcome == "success")
    if outcome == "error":
        assert "تعذر الاستيراد" in capsys.readouterr().err


def test_git_error_blocks_boot_check(monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
        assert boot.main() == 2


@pytest.mark.parametrize("url", ["https://github.com/org/repo.git", "git@github.com:org/repo", "ssh://git@github.com/org/repo.git"])
def test_ci_repository_names(url):
    with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=url)):
        assert ci.resolve_repo_slug() == "org/repo"


def test_unknown_remote_is_not_printed():
    remote = "https://example.invalid/private/project"
    with (
        patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=remote)),
        pytest.raises(SystemExit) as exc,
    ):
        ci.resolve_repo_slug()
    assert remote not in str(exc.value)


@pytest.mark.parametrize("script", [
    ROOT / ".agents/scripts/apply_form4_and_matrix.py",
    next((ROOT / ".gemini").rglob("insert_warning.py")),
])
def test_historical_patch_is_preview_only(script, tmp_path):
    mirror = tmp_path / script.relative_to(ROOT)
    mirror.parent.mkdir(parents=True)
    shutil.copyfile(script, mirror)
    helper = load_script(mirror)
    target = tmp_path / helper.TARGET
    target.parent.mkdir(parents=True)
    target.write_bytes(b"// synthetic Dart file\r\n")
    result = subprocess.run(
        [sys.executable, str(mirror)], cwd=tmp_path.parent, check=True, capture_output=True, encoding="utf-8"
    )
    assert result.stdout.strip() == "No applicable changes."
    assert target.read_bytes() == b"// synthetic Dart file\r\n"


def test_ci_status_encodes_branch_and_limit(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["ci_status.py", "--branch", "feature/test&more", "--limit", "4"])
    with (
        patch.object(ci, "resolve_repo_slug", return_value="org/repo"),
        patch.object(ci, "fetch_json", return_value={"workflow_runs": []}) as fetch,
        patch.object(sys, "stdout"),
    ):
        assert ci.main() == 0
    fetch.assert_called_once_with(f"{ci.API_ROOT}/org/repo/actions/runs?branch=feature%2Ftest%26more&per_page=4")


def test_release_diagnostic_overrides_inherited_url(tmp_path, monkeypatch):
    release = load_script(".claude/skills/release-check/check_release.py")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///other.db")
    with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
        report = []
        release.check_backend_boots(report, tmp_path)
    env = run.call_args.kwargs["env"]
    db = Path(env["DATABASE_PATH"])
    assert env["DATABASE_URL"] == f"sqlite:///{db.as_posix()}"
    assert not db.parent.exists()
    assert report[0][0] == "PASS"
