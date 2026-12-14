"""Tests for PKG-FIX: packaging canonical path, runtime asset bundling, BrokerMapping paths, and manifest parity."""
from __future__ import annotations

import warnings
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


# ─── Item 1: Canonical CI/installer path & deprecated package_clean_production_build ───

def test_ci_and_installer_use_canonical_package_production_path():
    workflow = (REPO_ROOT / ".github" / "workflows" / "build_and_release.yml").read_text(encoding="utf-8")
    iss = (REPO_ROOT / "installer" / "importflow_setup.iss").read_text(encoding="utf-8-sig")

    assert "package_production.py" in workflow
    assert "package_clean_production_build.py" not in workflow
    assert "bundle_guard.py" in workflow
    assert "installer/importflow_setup.iss" in workflow
    assert r"..\dist\Sorour_Logistics_Standalone\*" in iss
    assert "*.db" in iss


def test_clean_production_build_is_marked_deprecated_and_fails_on_db(tmp_path, monkeypatch):
    import scripts.package_clean_production_build as legacy_pkg

    doc = (legacy_pkg.__doc__ or "").lower()
    assert "deprecated" in doc
    assert getattr(legacy_pkg, "DEPRECATED", False) is True

    # Simulate a source tree containing a .db file and verify fail-closed behaviour
    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    (fake_root / "sorour_logistics.db").write_text("fake", encoding="utf-8")
    fake_dist = fake_root / "dist"
    fake_dist.mkdir()

    monkeypatch.setattr(legacy_pkg, "ROOT", fake_root)
    monkeypatch.setattr(legacy_pkg, "DIST", fake_dist)
    monkeypatch.setattr(legacy_pkg, "STANDALONE", fake_dist / "Sorour_Logistics_Standalone")
    monkeypatch.setattr(legacy_pkg, "DESKTOP", fake_dist / "Sorour_Logistics_Desktop")
    monkeypatch.setattr(legacy_pkg, "WEB", fake_dist / "Sorour_Logistics_Web")
    monkeypatch.setattr(legacy_pkg, "RELEASES", fake_dist / "releases")
    monkeypatch.setattr(legacy_pkg, "DB_SRC", fake_root / "sorour_logistics.db")

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with pytest.raises((SystemExit, RuntimeError)):
            legacy_pkg.main()
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)


def test_clean_production_build_fails_if_db_in_dist_even_when_root_has_no_db(tmp_path, monkeypatch):
    import scripts.package_clean_production_build as legacy_pkg

    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    fake_dist = fake_root / "dist"
    (fake_dist / "Sorour_Logistics_Standalone").mkdir(parents=True)
    (fake_dist / "Sorour_Logistics_Standalone" / "extra.db").write_text("fake", encoding="utf-8")

    monkeypatch.setattr(legacy_pkg, "ROOT", fake_root)
    monkeypatch.setattr(legacy_pkg, "DIST", fake_dist)
    monkeypatch.setattr(legacy_pkg, "STANDALONE", fake_dist / "Sorour_Logistics_Standalone")
    monkeypatch.setattr(legacy_pkg, "DESKTOP", fake_dist / "Sorour_Logistics_Desktop")
    monkeypatch.setattr(legacy_pkg, "WEB", fake_dist / "Sorour_Logistics_Web")
    monkeypatch.setattr(legacy_pkg, "RELEASES", fake_dist / "releases")
    monkeypatch.setattr(legacy_pkg, "DB_SRC", fake_root / "sorour_logistics.db")

    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        with pytest.raises((SystemExit, RuntimeError)):
            legacy_pkg.main()
