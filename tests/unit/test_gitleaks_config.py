"""Hermetic guard tests ensuring .gitleaks.toml enables default secret rules with no allowlists."""
from __future__ import annotations

import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GITLEAKS_CONFIG = REPO_ROOT / ".gitleaks.toml"


def test_gitleaks_config_enables_default_ruleset() -> None:
    """Verify .gitleaks.toml extends the built-in default ruleset via useDefault = true."""
    assert GITLEAKS_CONFIG.is_file(), f"Missing {GITLEAKS_CONFIG}"
    with GITLEAKS_CONFIG.open("rb") as fh:
        config = tomllib.load(fh)

    assert isinstance(config.get("title"), str) and config["title"].strip()
    extend = config.get("extend")
    assert isinstance(extend, dict), ".gitleaks.toml must define an [extend] section"
    assert extend.get("useDefault") is True, (
        ".gitleaks.toml must set extend.useDefault = true so gitleaks does not run an empty ruleset"
    )


def test_gitleaks_config_has_no_allowlist_section() -> None:
    """Zero-tolerance: .gitleaks.toml must not define [allowlist] or [[allowlists]]."""
    raw = GITLEAKS_CONFIG.read_text(encoding="utf-8")
    assert "[allowlist]" not in raw, ".gitleaks.toml must contain NO [allowlist] section"
    with GITLEAKS_CONFIG.open("rb") as fh:
        config = tomllib.load(fh)
    assert "allowlist" not in config, ".gitleaks.toml must not define an allowlist table"
    assert "allowlists" not in config, ".gitleaks.toml must not define allowlists"
