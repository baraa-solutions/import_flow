"""
Audit Script: Check multi-PO consistency across existing Import Files.
Validates:
- Every PO in po_ids exists.
- PO company_id matches import file company_id.
- PO supplier_id matches import file supplier_id.
- No duplicate PO IDs in po_ids.
- PO is not already fully allocated to another import file.

Read-only: does not modify or delete any existing records.
"""

import sys
import os
import json
import argparse

# Ensure project root is on PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.database import SessionLocal
from modules.import_files.service import audit_import_files_po_consistency


def main():
    parser = argparse.ArgumentParser(
        description="Audit existing Import Files for multi-PO consistency violations (read-only)."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON results instead of human-readable report.",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        report = audit_import_files_po_consistency(db)

        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["violating_files_count"] == 0 else 1

        print("=" * 80)
        print("  IMPORT FLOW ERP — MULTI-PO CONSISTENCY AUDIT REPORT (ملفات الشحنات)")
        print("=" * 80)
        print(f"Total import files scanned:       {report['total_files_scanned']}")
        print(f"Import files with linked POs:      {report['files_with_pos']}")
        print(f"Compliant files:                   {report['compliant_files_count']}")
        print(f"Violating files found:             {report['violating_files_count']}")
        print("-" * 80)

        if report["violating_files_count"] == 0:
            print("✅ All import files are strictly compliant with multi-PO consistency rules.")
            print("   لا توجد أي مخالفات في ربط أوامر الشراء بملفات الاستيراد.")
            print("=" * 80)
            return 0

        print("⚠️ VIOLATIONS DETECTED (قائمة ملفات الشحنات المخالفة):\n")
        for idx, v in enumerate(report["violations"], start=1):
            file_ref = v["custom_file_number"] or v["import_file_code"]
            print(f"[{idx}] Import File: {file_ref} (ID: {v['import_file_id']})")
            print(f"    Company ID: {v['company_id']} ({v['company_name']})")
            print(f"    Supplier ID: {v['supplier_id']} ({v['supplier_name']})")
            print(f"    Linked PO IDs: {v['po_ids']}")
            print("    Issues:")
            for issue in v["issues"]:
                print(f"      - [{issue['reason']}] PO #{issue['po_number'] or issue['po_id']}:")
                print(f"        {issue['detail_ar']}")
                print(f"        {issue['detail_en']}")
            print()

        print("=" * 80)
        print("NOTE: Existing records were NOT modified or deleted.")
        print("Please review and resolve the flagged files above via the ERP form or update API.")
        print("=" * 80)
        return 1

    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
