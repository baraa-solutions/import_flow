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


# ─── Item 3: broker_mappings.json in AppData with non-destructive legacy migration (sys.frozen) ───

def test_broker_mappings_frozen_reads_writes_appdata_and_copies_legacy_without_deleting(tmp_path, monkeypatch):
    import json
    import sys
    import modules.expense_catalog.broker_mapping_service as bms

    app_dir = tmp_path / "ProgramFiles" / "Sorour Logistics"
    meipass = tmp_path / "_MEI12345"
    appdata = tmp_path / "AppData" / "Roaming"
    (app_dir / "data").mkdir(parents=True)
    meipass.mkdir(parents=True)
    appdata.mkdir(parents=True)

    legacy_file = app_dir / "data" / "broker_mappings.json"
    legacy_payload = {
        "acc": {
            "رسوم ارضيات": {
                "broker_name": "ACC",
                "broker_key": "acc",
                "raw_item_name": "رسوم أرضيات",
                "item_key": "رسوم ارضيات",
                "catalog_code": "PORT-STORAGE",
                "code": "PORT-STORAGE",
                "canonical_name_ar": "أرضيات",
                "category": "Port",
                "unit_type": "fixed",
                "confidence_score": 1.0,
                "match_confidence": "high",
                "source": "broker_memory",
            }
        }
    }
    legacy_file.write_text(json.dumps(legacy_payload, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "backend.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(bms.BrokerMappingMemoryService, "_cache", {})
    monkeypatch.setattr(bms.BrokerMappingMemoryService, "_loaded", False)

    expected_target = (appdata / "SorourLogistics" / "data" / "broker_mappings.json").resolve()
    assert bms.BrokerMappingMemoryService.resolve_mappings_file().resolve() == expected_target
    assert meipass.resolve() not in expected_target.parents

    # Reading copies legacy -> AppData without deleting legacy_file
    found = bms.BrokerMappingMemoryService.get_mapping("ACC", "رسوم أرضيات")
    assert found is not None
    assert found["code"] == "PORT-STORAGE"
    assert expected_target.is_file()
    assert legacy_file.is_file()

    # Writing new mapping persists in AppData, not in ProgramFiles or _MEIPASS
    bms.BrokerMappingMemoryService.remember_mapping("ACC", "كشف معاينة", "PROC-INSPECT")
    persisted = json.loads(expected_target.read_text(encoding="utf-8"))
    assert "كشف معاينه" in persisted["acc"]
    assert not (meipass / "data" / "broker_mappings.json").exists()
    assert "كشف معاينه" not in json.loads(legacy_file.read_text(encoding="utf-8"))["acc"]


def test_broker_mappings_frozen_does_not_overwrite_existing_appdata_with_legacy(tmp_path, monkeypatch):
    import json
    import sys
    import modules.expense_catalog.broker_mapping_service as bms

    app_dir = tmp_path / "app"
    appdata = tmp_path / "appdata"
    (app_dir / "data").mkdir(parents=True)
    target_dir = appdata / "SorourLogistics" / "data"
    target_dir.mkdir(parents=True)

    legacy_file = app_dir / "data" / "broker_mappings.json"
    legacy_file.write_text(json.dumps({"acc": {"قديم": {"code": "OLD-CODE"}}}), encoding="utf-8")

    new_file = target_dir / "broker_mappings.json"
    new_file.write_text(json.dumps({"acc": {"جديد": {"code": "NEW-CODE"}}}), encoding="utf-8")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "backend.exe"))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(bms.BrokerMappingMemoryService, "_cache", {})
    monkeypatch.setattr(bms.BrokerMappingMemoryService, "_loaded", False)

    assert bms.BrokerMappingMemoryService.get_mapping("ACC", "جديد")["code"] == "NEW-CODE"
    assert bms.BrokerMappingMemoryService.get_mapping("ACC", "قديم") is None


# ─── Item 4: Single warning log on missing runtime files without changing behaviour ───

def test_missing_cargox_template_logs_single_warning_and_keeps_fallback(tmp_path, monkeypatch, caplog):
    import logging
    import modules.cargox.excel_invoice_service as eis
    from modules.cargox.schemas import StandardInvoiceLineItem, StandardInvoicePayload

    missing_tpl = tmp_path / "missing_cargox_invoice_template.xlsx"
    monkeypatch.setattr(eis, "TEMPLATE_PATH", str(missing_tpl))
    monkeypatch.setattr(eis, "_warned_missing_template_paths", set(), raising=False)
    monkeypatch.setattr(eis, "app_base_dir", lambda: tmp_path)

    payload = StandardInvoicePayload(
        seller_name="Test Seller",
        buyer_name="Test Buyer",
        invoice_number="INV-1",
        items=[
            StandardInvoiceLineItem(
                hs_code="3920620000",
                country_of_origin="CN",
                description="Item A",
                quantity=1,
                unit_price=10.0,
            )
        ],
    )
    with caplog.at_level(logging.WARNING, logger=eis.__name__):
        b1 = eis.generate_standard_invoice_excel_bytes(payload)
        b2 = eis.generate_standard_invoice_excel_bytes(payload)

    assert len(b1) > 0 and len(b2) > 0
    warn_msgs = [r.message for r in caplog.records if r.levelno == logging.WARNING and "template" in r.message.lower()]
    assert len(warn_msgs) == 1


def test_missing_cargox_cities_cache_logs_single_warning_and_uses_empty_fallback(tmp_path, monkeypatch, caplog):
    import logging
    import modules.cargox.city_port_resolver as cpr

    missing_cache = tmp_path / "missing_cargox_cities_cache.json"
    monkeypatch.setattr(cpr, "CACHE_PATH", str(missing_cache))
    monkeypatch.setattr(cpr, "_warned_missing_cache_paths", set(), raising=False)
    monkeypatch.setattr(cpr, "app_base_dir", lambda: tmp_path)

    with caplog.at_level(logging.WARNING, logger=cpr.__name__):
        monkeypatch.setattr(cpr, "_CACHE_DATA", None)
        monkeypatch.setattr(cpr, "_CITIES_BY_COUNTRY", {})
        c1 = cpr.resolve_city_code(country_code="CN")
        monkeypatch.setattr(cpr, "_CACHE_DATA", None)
        monkeypatch.setattr(cpr, "_CITIES_BY_COUNTRY", {})
        c2 = cpr.resolve_city_code(country_code="CN")

    assert c1 == "CNSHA" and c2 == "CNSHA"
    warn_msgs = [r.message for r in caplog.records if r.levelno == logging.WARNING and "cache" in r.message.lower()]
    assert len(warn_msgs) == 1


def test_missing_version_json_logs_single_warning_and_returns_unknown(tmp_path, monkeypatch, caplog):
    import logging
    import utils.db_safety as db_safety

    missing_ver = tmp_path / "version.json"
    monkeypatch.setattr(db_safety, "app_base_dir", lambda: tmp_path)
    monkeypatch.setattr(db_safety, "_warned_missing_version_paths", set(), raising=False)

    with caplog.at_level(logging.WARNING, logger="db_safety"):
        v1 = db_safety.read_installed_version()
        v2 = db_safety.read_installed_version()

    assert v1 == db_safety.UNKNOWN_VERSION and v2 == db_safety.UNKNOWN_VERSION
    warn_msgs = [r.message for r in caplog.records if r.levelno == logging.WARNING and str(missing_ver) in str(r.getMessage())]
    assert len(warn_msgs) == 1


def test_missing_incoterms_data_logs_single_warning_and_raises_file_not_found(tmp_path, monkeypatch, caplog):
    import logging
    import modules.incoterms.incoterms_matrix as im

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(im, "_warned_missing_incoterms_paths", set(), raising=False)
    missing_path = tmp_path / "nonexistent_incoterms.json"

    # Point module-relative candidates to tmp_path so real repo incoterms_data.json is not found
    fake_file = tmp_path / "a" / "b" / "incoterms_matrix.py"
    fake_file.parent.mkdir(parents=True)
    monkeypatch.setattr(im, "__file__", str(fake_file))

    with caplog.at_level(logging.WARNING, logger=im.__name__):
        with pytest.raises(FileNotFoundError):
            im.IncotermsMatrix.from_json_file(missing_path)
        with pytest.raises(FileNotFoundError):
            im.IncotermsMatrix.from_json_file(missing_path)

    warn_msgs = [r.message for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warn_msgs) == 1


def test_missing_broker_mappings_logs_single_warning_and_returns_none(tmp_path, monkeypatch, caplog):
    import logging
    import sys
    import modules.expense_catalog.broker_mapping_service as bms

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app" / "backend.exe"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(bms, "_LEGACY_FALLBACK_ENABLED", False, raising=False)
    monkeypatch.setattr(bms.BrokerMappingMemoryService, "_warned_missing_paths", set(), raising=False)

    with caplog.at_level(logging.WARNING, logger=bms.__name__):
        monkeypatch.setattr(bms.BrokerMappingMemoryService, "_loaded", False)
        assert bms.BrokerMappingMemoryService.get_mapping("ACC", "anything") is None
        monkeypatch.setattr(bms.BrokerMappingMemoryService, "_loaded", False)
        assert bms.BrokerMappingMemoryService.get_mapping("ACC", "anything") is None

    warn_msgs = [r.message for r in caplog.records if r.levelno == logging.WARNING and "broker_mappings" in r.message]
    assert len(warn_msgs) == 1


def test_missing_toast_script_and_drift_ignore_log_single_warning(tmp_path, monkeypatch, caplog):
    import logging
    import sys
    import modules.system_observability.alert_dispatcher as ad
    import scripts.check_schema_drift as csd

    missing_toast = tmp_path / "send_windows_toast.ps1"
    monkeypatch.setattr(ad, "TOAST_SCRIPT_PATH", missing_toast)
    monkeypatch.setattr(ad, "_warned_missing_toast_paths", set(), raising=False)
    monkeypatch.setattr(sys, "platform", "win32")

    dispatcher = ad.AlertDispatcher()
    payload = ad.AlertPayload(
        condition_key="TEST_KEY",
        title="T",
        message="M",
        severity="INFO",
        channels=["TOAST"],
        target_tab="deep-health",
    )
    with caplog.at_level(logging.WARNING, logger=ad.logger.name):
        dispatcher.send_toast(payload)
        dispatcher.send_toast(payload)
    toast_warns = [r for r in caplog.records if r.name == ad.logger.name and r.levelno == logging.WARNING]
    assert len(toast_warns) == 1

    missing_ignore = tmp_path / "schema_drift_ignore.txt"
    monkeypatch.setattr(csd, "_warned_missing_ignore_paths", set(), raising=False)
    with caplog.at_level(logging.WARNING, logger=csd.logger.name):
        rules1, comments1 = csd.load_ignore_rules(missing_ignore)
        rules2, comments2 = csd.load_ignore_rules(missing_ignore)
    assert comments1 == [] and comments2 == []
    assert all(len(v) == 0 for v in rules1.values())
    drift_warns = [r for r in caplog.records if r.name == csd.logger.name and r.levelno == logging.WARNING]
    assert len(drift_warns) == 1


# ─── Item 5: runtime_files_manifest.json parity with packaging scripts ───

def test_runtime_files_manifest_matches_packaging_scripts():
    import json
    import os
    import importlib
    import build_backend_exe
    import package_production
    import scripts.release.bundle_guard as bundle_guard

    manifest_path = REPO_ROOT / "scripts" / "release" / "runtime_files_manifest.json"
    assert manifest_path.is_file(), f"Missing manifest at {manifest_path}"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    bundled = manifest["bundled_assets"]
    # 1. Every bundled source exists in the repository
    for entry in bundled:
        src = REPO_ROOT.joinpath(*entry["source"].split("/"))
        if entry["kind"] == "directory":
            assert src.is_dir(), src
        else:
            assert src.is_file(), src
        assert bundle_guard.classify_relative_path(tuple(entry["source"].split("/")), entry["kind"] == "directory") is None

    # 2. Bidirectional parity with build_backend_exe.py --add-data
    cmd = build_backend_exe.build_pyinstaller_command()
    add_data = [cmd[i + 1] for i, item in enumerate(cmd) if item == "--add-data"]
    actual_pyi = {
        (
            Path(spec.split(os.pathsep, 1)[0]).resolve().relative_to(REPO_ROOT.resolve()).as_posix(),
            spec.split(os.pathsep, 1)[1],
        )
        for spec in add_data
    }
    expected_pyi = {
        (entry["source"], entry["pyinstaller_dest"])
        for entry in bundled
        if entry["pyinstaller_dest"] is not None
    }
    assert actual_pyi == expected_pyi

    # 3. Bidirectional parity with package_production.py REQUIRED_RUNTIME_FILES
    actual_standalone = set(package_production.REQUIRED_RUNTIME_FILES)
    expected_standalone = {
        (entry["source"], entry["standalone_dest"])
        for entry in bundled
        if entry["standalone_dest"] is not None
    }
    assert actual_standalone == expected_standalone

    # 4. Forbidden bundle patterns match bundle_guard.py
    expected_forbidden = set(bundle_guard.FORBIDDEN_FILE_PATTERNS.keys()) | {
        f"{d}/" for d in bundle_guard.FORBIDDEN_DIR_NAMES.keys()
    }
    assert set(manifest["forbidden_from_bundle"]) == expected_forbidden

    # 5. Deprecated scripts listed in manifest actually carry DEPRECATED=True
    for script_rel in manifest["deprecated_scripts"]:
        mod_name = script_rel[:-3].replace("/", ".")
        mod = importlib.import_module(mod_name)
        assert getattr(mod, "DEPRECATED", False) is True
