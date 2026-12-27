"""
Script to prepare and verify the clean production database according to the exact user criteria:
Preserve ONLY:
1. جدول العملات (Currencies & Exchange Rates)
2. جدول الموانىء (Transport Locations / Ports, Terminals, Countries)
3. جدول الشركاء بالكامل (External Service Providers / Partners - All 31 partners)
4. جدول الشركات المستورده (Import Companies - 2 real client companies)
5. جدول الشركات الاجنبيه (Suppliers - 2 real foreign companies, removing test suppliers)
6. جدول التعريفه الجمركيه (Customs Tariffs, Fee Codes, Preferential Agreements, Tax Rates)
7. جدول Incoterms (Incoterms 2020, Responsibilities Matrix, Cost Items)
8. Coded Reference Expense Catalog (Expense Catalog & Clearance Expense Types)
Along with Core RBAC & Reference:
- Users (1 admin), Roles, Permissions, Role Permissions, Package Types, Units of Measure,
  System Parameters, Dependency Map, Guide Entries, Alembic Version.

All operational tables (import_files, shipment_bookings, shipment_vessel_trackings, vessels,
audit_logs, production_sync_logs, etc.) are verified to be 0 records.
"""

import argparse
import os
import sys
import sqlite3
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.db_script_guard import (  # noqa: E402
    add_target_arguments,
    guard_target,
    run_cli_action,
)
from utils.db_safety import sqlite_online_backup  # noqa: E402


def prepare_clean_production_db(
    db_path=None,
    *,
    confirm: bool = False,
    backups_dir=None,
    sync_targets=(),
):
    backup = guard_target(
        db_path,
        confirm=confirm,
        tag="prepare_clean_production_db",
        backups_dir=backups_dir,
    )
    target_db = Path(db_path)

    print("=" * 80)
    print("      Preparing & Verifying Clean Production Database for Sorour Logistics ERP")
    print("=" * 80)

    if backup is not None:
        print(f"[1/6] Created verified pre-cleaning backup: {backup.path.name} ({backup.size_bytes} bytes)")

    # 2. Connect to database
    conn = sqlite3.connect(str(target_db))
    try:
        cur = conn.cursor()

        # 3. Clean operational test records
        print("[2/6] Cleaning operational test records...")
    
        # Clean test suppliers (keep only real foreign suppliers, remove test ones)
        cur.execute("DELETE FROM suppliers WHERE supplier_code IN ('SUP-TEST-EXPORT', 'SUP-613d98') OR company_name LIKE '%Test%' OR supplier_code LIKE 'CHARIDOC%';")
        print(f"      Removed test suppliers, remaining real suppliers: {cur.execute('SELECT count(*) FROM suppliers;').fetchone()[0]}")

        # Clean test import companies (keep only the 2 real client companies: Archi Brands and SCAS)
        cur.execute("DELETE FROM import_companies WHERE importer_name LIKE '%Test%' OR importer_name = 'ECO ASSOCIATES' OR company_id > 2;")
        print(f"      Remaining real import companies: {cur.execute('SELECT count(*) FROM import_companies;').fetchone()[0]}")

        # Clean test import files and associated operational records
        operational_tables_to_clear = [
            "shipment_vessel_trackings",
            "shipment_bookings",
            "vessels",
            "import_files",
            "audit_logs",
            "production_sync_logs",
            "purchase_orders",
            "po_line_items",
            "packing_list_items",
            "projects",
            "cargox_customs_invoice_tracks",
            "cargo_shipping_records",
            "customs_clearance_records",
            "warehouse_receiving_records",
            "inland_transport_bookings",
            "smart_tasks",
            "system_notifications"
        ]

        for tbl in operational_tables_to_clear:
            try:
                cur.execute(f"DELETE FROM \"{tbl}\";")
            except sqlite3.OperationalError as e:
                print(f"      Note on table {tbl}: {e}")

        conn.commit()

        # 4. Run VACUUM & PRAGMA integrity_check
        print("[3/6] Running VACUUM and database integrity check...")
        cur.execute("VACUUM;")
        cur.execute("PRAGMA integrity_check;")
        integrity = cur.fetchone()[0]
        print(f"      Integrity check result: {integrity}")
        assert integrity == "ok", f"Database integrity check failed: {integrity}"

        # 5. Verification of all preserved master data tables
        print("[4/6] Verifying preserved master data tables:")
        checks = [
            ("جدول العملات (currencies)", "currencies", 10),
            ("جدول أسعار الصرف (exchange_rates)", "exchange_rates", 35),
            ("جدول الموانئ (transport_locations)", "transport_locations", 247),
            ("جدول المحطات (terminals)", "terminals", 7),
            ("جدول الدول (countries)", "countries", 7),
            ("جدول الشركاء بالكامل (external_service_providers)", "external_service_providers", 31),
            ("جدول الشركات المستوردة (import_companies)", "import_companies", 2),
            ("جدول الشركات الأجنبية (suppliers)", "suppliers", 2),
            ("جدول التعريفة الجمركية (customs_tariffs)", "customs_tariffs", 10),
            ("جدول بنود الرسوم (fee_codes)", "fee_codes", 4),
            ("جدول الاتفاقيات التفضيلية (preferential_agreements)", "preferential_agreements", 4),
            ("جدول نسب الضرائب (tax_rates)", "tax_rates", 2),
            ("جدول Incoterms 2020", "incoterms", 11),
            ("مصفوفة مسؤوليات Incoterms", "incoterm_responsibilities", 187),
            ("جدول بنود التكاليف (cost_items)", "cost_items", 17),
            ("Coded Reference Expense Catalog (expense_catalog)", "expense_catalog", 53),
            ("أنواع مصروفات التخليص (clearance_expense_types)", "clearance_expense_types", 10),
            ("أنواع الطرود (package_types)", "package_types", 24),
            ("وحدات القياس (units_of_measure)", "units_of_measure", 17),
            ("مستخدم النظام (users)", "users", 1),
            ("إصدار المايجريشن (alembic_version)", "alembic_version", 1),
        ]

        all_passed = True
        for label, tbl, expected in checks:
            cur.execute(f"SELECT count(*) FROM \"{tbl}\";")
            cnt = cur.fetchone()[0]
            status = "OK" if cnt >= expected else "WARN"
            print(f"  [{status}] {label:<50}: {cnt} (Expected: >={expected})")
            if cnt < expected:
                all_passed = False

        # 6. Verify ALL operational tables are 0
        print("\n[5/6] Verifying all operational tables are 0 records:")
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        all_db_tables = [r[0] for r in cur.fetchall() if not r[0].startswith('sqlite_')]
    
        master_whitelist = {c[1] for c in checks} | {
            "roles", "permissions", "role_permissions", "system_parameters",
            "recalculation_dependency_map", "guide_entries", "guide_entry_scopes",
            "budget_variance_settings", "email_settings",
            "carriers", "terminal_storage_rates", "carrier_demurrage_rates"
        }

        operational_clean = True
        for tbl in all_db_tables:
            if tbl not in master_whitelist:
                cur.execute(f"SELECT count(*) FROM \"{tbl}\";")
                cnt = cur.fetchone()[0]
                if cnt > 0:
                    print(f"  [FAIL] Operational table '{tbl}' has {cnt} records!")
                    operational_clean = False

        if operational_clean:
            print("  [SUCCESS] All operational/transactional tables have EXACTLY 0 records!")
    finally:
        conn.close()

    # 7. Sync clean database only to explicitly specified targets
    print("\n[6/6] Syncing clean production database to explicit targets...")
    for raw_dest in sync_targets:
        dest = Path(raw_dest)
        guard_target(
            dest,
            confirm=confirm,
            tag="prepare_clean_production_db_sync",
            backups_dir=backups_dir,
            forbid=(target_db,),
        )
        sqlite_online_backup(target_db, dest, overwrite=True)
        print(f"      Synced to: {dest} ({dest.stat().st_size} bytes)")
    if not sync_targets:
        print("      (no --sync-target provided; skipped bundle sync)")

    print("\n" + "=" * 80)
    if all_passed and operational_clean:
        print("  🎉 PRODUCTION DATABASE IS 100% CLEAN AND VERIFIED TO MATCH ALL USER CRITERIA!")
    else:
        print("  ⚠️ Verification completed with warnings.")
    print("=" * 80)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Prepare and verify a clean production SQLite database copy."
    )
    add_target_arguments(parser, target_help="Target SQLite database path to clean and verify")
    parser.add_argument(
        "--confirm-live", dest="confirm", action="store_true",
        help="Alias for --confirm: confirm modifying the target database (a verified backup is taken first)",
    )
    parser.add_argument(
        "--sync-target", dest="sync_targets", action="append", default=[], metavar="PATH",
        help="Optional explicit bundle DB path to overwrite with the verified clean DB (repeatable)",
    )
    args = parser.parse_args(argv)
    return run_cli_action(
        args,
        lambda target, backups_dir: prepare_clean_production_db(
            target,
            confirm=True,
            backups_dir=backups_dir,
            sync_targets=args.sync_targets,
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
