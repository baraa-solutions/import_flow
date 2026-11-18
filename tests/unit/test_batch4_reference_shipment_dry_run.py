"""
End-to-End Dry Run: Reference Shipment Validation across Batch 4 Rules
tests/unit/test_batch4_reference_shipment_dry_run.py

Reference Shipment Data:
- ACID: 5281534391025810014
- Importer: SCAS FOR CONSTRUCTION AND FINISHING (Tax ID 528153439)
- Exporter: Suzhou Yuheng Textile Co., Ltd.
- Invoice: YH20260901-3, USD 39,820.00, EXW
- Packing List: 180 ctns, 1,800 pcs, 12,840 kg GW, 12,480 kg NW, 60 CBM
  (12mm line: 11 color rows = 140 ctns / 1,400 pcs)
- B/L: NBCY2609067, on-board 2026-10-14, marks blank or N/M
- COO: 26C314120383/00002, issued 2026-10-22, marked ISSUED RETROSPECTIVELY, marks N/M
- Form 4: 540024412600076900, issued 2026-11-09, USD 39,820, Advance Payment
"""

import pytest
from decimal import Decimal
from datetime import date

from modules.import_documentation.packing_variants_service import (
    validate_variant_sums,
    extract_variant_rows_from_text,
)
from modules.import_documentation.amount_words_check import check_amount_words
from modules.import_documentation.certificate_review_service import (
    normalize_shipping_marks,
    check_coo_bl_marks,
)
from modules.import_documentation.ai_commercial_doc_parser import (
    extract_commercial_invoice_data,
)
from modules.import_documentation.ai_certificate_parser import (
    extract_coo_china_ccpit_text,
)


def test_dry_run_reference_shipment_batch4_baseline():
    """
    Baseline dry run: The reference shipment documents conform to all commercial requirements.
    All Batch 4 checks must PASS with zero warnings and zero blockers.
    """
    # 1. WP-4G: Packing Variants Breakdown Check
    line_12mm = {
        "item_code": "PET Acoustic Panels 12mm",
        "description": "PET Acoustic Panels Thickness:12mm Size:1220*2840mm",
        "qty_pkg": 140,
        "qty_pcs": 1400,
    }
    variants_11_colors = [
        {"variant_code": "YH-808", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-658", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-815", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-833", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-647", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-810", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-656", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-657", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-646", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-605", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-628", "cartons": 10, "pcs": 100},
    ]
    # Sums = 140 ctns, 1,400 pcs
    finding_pl = validate_variant_sums(line_12mm, variants_11_colors)
    assert finding_pl is None, f"Expected 0 findings on reference packing variants, got: {finding_pl}"

    # 2. WP-4F: Invoice Amount in Words Check
    invoice_numeric_total = 39820.00
    invoice_currency = "USD"
    invoice_words_sentence = "SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY."
    finding_inv = check_amount_words(
        numeric_total=invoice_numeric_total,
        currency=invoice_currency,
        text=invoice_words_sentence,
        payment_mode="ADVANCE_PAYMENT",
    )
    assert finding_inv is None, f"Expected 0 findings on reference invoice amount words, got: {finding_inv}"

    # 3. WP-4C: COO Shipping Marks Check
    coo_marks = "N/M"
    bl_marks = "N/M"
    finding_coo = check_coo_bl_marks(coo_marks, bl_marks)
    assert finding_coo is None, f"Expected 0 findings on reference COO marks N/M, got: {finding_coo}"


def test_dry_run_anomaly_injections():
    """
    Anomaly injection dry run:
    Simulates deliberate errors across each dimension and verifies expected rule firing.
    """
    # Anomaly 1: WP-4G packing variant sum mismatch
    line_12mm = {"item_code": "12mm", "qty_pkg": 140, "qty_pcs": 1400}
    corrupted_variants = [
        {"variant_code": "YH-808", "cartons": 15, "pcs": 100},  # +5 ctns
        {"variant_code": "YH-658", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-815", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-833", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-647", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-810", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-656", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-657", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-646", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-605", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-628", "cartons": 10, "pcs": 100},
    ]
    f_pl = validate_variant_sums(line_12mm, corrupted_variants)
    assert f_pl is not None
    assert f_pl["code"] == "PL_VARIANT_SUM_MISMATCH"
    assert f_pl["severity"] == "WARNING"

    # Anomaly 2: WP-4F invoice words mismatch
    f_inv = check_amount_words(39820.00, "USD", "SAY TOTAL USD FORTY THOUSAND ONLY.")
    assert f_inv is not None
    assert f_inv["code"] == "INV_AMOUNT_WORDS_MISMATCH"
    assert f_inv["severity"] == "WARNING"

    # Anomaly 2b: WP-4F documentary credit escalation
    f_inv_lc = check_amount_words(39820.00, "USD", "SAY TOTAL USD FORTY THOUSAND ONLY.", payment_mode="LC")
    assert f_inv_lc is not None
    assert f_inv_lc["code"] == "INV_AMOUNT_WORDS_MISMATCH"
    assert f_inv_lc["severity"] == "CRITICAL"

    # Anomaly 3: WP-4C shipping marks conflict
    f_marks = check_coo_bl_marks("SCAS / 1-180", "NZLU4212407 / 1-180")
    assert f_marks is not None
    assert f_marks["code"] == "COO_BL_MARKS_MISMATCH"
    assert f_marks["severity"] == "WARNING"
