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


# ─── Item 2: Bundling cargox_invoice_template.xlsx, cargox_cities_cache.json, incoterms_data.json, version.json ───

def test_build_backend_exe_bundles_cargox_assets_and_incoterms():
    import os
    import build_backend_exe

    cmd = build_backend_exe.build_pyinstaller_command()
    add_data = [cmd[i + 1] for i, item in enumerate(cmd) if item == "--add-data"]
    parsed = {}
    for spec in add_data:
        src, dst = spec.split(os.pathsep, 1)
        parsed[Path(src).name] = (Path(src), dst)

    assert "cargox_invoice_template.xlsx" in parsed
    assert parsed["cargox_invoice_template.xlsx"][1] == "modules/cargox/templates"
    assert parsed["cargox_invoice_template.xlsx"][0].is_file()

    assert "cargox_cities_cache.json" in parsed
    assert parsed["cargox_cities_cache.json"][1] == "modules/cargox/templates"
    assert parsed["cargox_cities_cache.json"][0].is_file()

    assert "incoterms_data.json" in parsed
    assert parsed["incoterms_data.json"][1] == "."
    assert parsed["incoterms_data.json"][0].is_file()

    # version.json lives next to backend.exe (standalone), never inside sys._MEIPASS
    assert "version.json" not in parsed


def test_build_backend_refuses_when_required_runtime_asset_missing(tmp_path, monkeypatch):
    import build_backend_exe

    monkeypatch.setattr(build_backend_exe.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(build_backend_exe, "ROOT_DIR", tmp_path)
    # Create OCR models so only runtime assets are missing
    ocr_dir = tmp_path / "modules" / "import_documentation" / "models" / "arabic_ocr"
    ocr_dir.mkdir(parents=True)
    (ocr_dir / "rec.onnx").write_bytes(b"onnx")
    (ocr_dir / "dict.txt").write_text("a\n", encoding="utf-8")

    missing = build_backend_exe.missing_runtime_asset_inputs()
    assert any("cargox_invoice_template.xlsx" in m for m in missing)
    assert any("cargox_cities_cache.json" in m for m in missing)
    assert any("incoterms_data.json" in m for m in missing)

    def fail_run(*args, **kwargs):
        raise AssertionError("PyInstaller must not run when runtime assets are missing")

    monkeypatch.setattr(build_backend_exe.subprocess, "run", fail_run)
    assert build_backend_exe.build_backend() is False


def test_package_production_copies_all_four_runtime_files_without_modifying_version_json(tmp_path, monkeypatch):
    import package_production

    fake_root = tmp_path / "repo"
    fake_desktop_src = fake_root / "frontend" / "build" / "windows" / "x64" / "runner" / "Release"
    fake_desktop_src.mkdir(parents=True)
    (fake_desktop_src / "frontend.exe").write_bytes(b"MZ")
    fake_backend_exe = fake_root / "dist_backend" / "backend.exe"
    fake_backend_exe.parent.mkdir(parents=True)
    fake_backend_exe.write_bytes(b"MZ")

    version_bytes = b'{\n  "version": "2.7.0",\n  "build_number": 224\n}\n'
    (fake_root / "version.json").write_bytes(version_bytes)
    (fake_root / "incoterms_data.json").write_text("{}", encoding="utf-8")
    tpl_dir = fake_root / "modules" / "cargox" / "templates"
    tpl_dir.mkdir(parents=True)
    (tpl_dir / "cargox_invoice_template.xlsx").write_bytes(b"xlsx-bytes")
    (tpl_dir / "cargox_cities_cache.json").write_text('{"all_cities": {}}', encoding="utf-8")

    fake_dist = fake_root / "dist"
    fake_standalone = fake_dist / "Sorour_Logistics_Standalone"

    monkeypatch.setattr(package_production, "ROOT_DIR", fake_root)
    monkeypatch.setattr(package_production, "DIST_DIR", fake_dist)
    monkeypatch.setattr(package_production, "STANDALONE_DEST", fake_standalone)
    monkeypatch.setattr(package_production, "DESKTOP_SRC", fake_desktop_src)
    monkeypatch.setattr(package_production, "BACKEND_EXE", fake_backend_exe)
    monkeypatch.setattr(package_production, "APP_ICON_SRC", fake_root / "installer" / "app_icon.ico")

    assert package_production.copy_standalone_package() is True

    assert (fake_standalone / "version.json").read_bytes() == version_bytes
    assert (fake_root / "version.json").read_bytes() == version_bytes
    assert (fake_standalone / "incoterms_data.json").is_file()
    assert (fake_standalone / "modules" / "cargox" / "templates" / "cargox_invoice_template.xlsx").is_file()
    assert (fake_standalone / "modules" / "cargox" / "templates" / "cargox_cities_cache.json").is_file()
