"""
End-to-End Integration Dry-Run on Reference Shipment for Batch 1
tests/integration/test_batch1_reference_shipment_e2e.py

Reference Shipment Data:
- ACID: 5281534391025810014 (Tax ID: 528153439, Card: 700012012)
- Importer: SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات
- Exporter: Suzhou Yuheng Textile Co., Ltd.
- Invoice: YH20260901-3 dated 2026-09-01, USD 39,820, Incoterm EXW
- Packing list: 180 cartons, 1,800 pcs, GW 12,840 kg, NW 12,480 kg, 60 CBM
- B/L: NBCY2609067, on-board 2026-10-14, 3 original B/Ls, freight section blank
- Container: NZLU4212407 / seal NZL124852 / 40'HQ, delivery agent Vertex Express
"""

from datetime import date
from unittest.mock import MagicMock
import pytest

from modules.import_documentation.ai_bl_parser import extract_number_of_originals
from modules.original_documents_collection.service import check_bl_originals_completeness
from modules.purchase_orders.display import display_description
from modules.smart_document_upload.cross_checker import cross_check_invoice_vs_bl
from modules.financial_settlement.exw_freight_accrual import (
    sync_exw_freight_accrual,
    resolve_awarded_freight_estimate,
)


def test_batch1_e2e_reference_shipment_full_workflow():
    # ── 1. WP-1A: Draft B/L Review - Originals Issued Extraction ──────────────
    bl_sample_text = """
    OCEAN BILL OF LADING
    B/L NO: NBCY2609067
    SHIPPER: SUZHOU YUHENG TEXTILE CO., LTD.
    CONSIGNEE: SCAS FOR CONSTRUCTION AND FINISHING
    NOTIFY: SCAS FOR CONSTRUCTION AND FINISHING, TAX ID: 528153439
    ACID NUMBER: 5281534391025810014
    PORT OF LOADING: SHANGHAI, CHINA
    PORT OF DISCHARGE: EL DEKHEILA / ALEXANDRIA, EGYPT
    NUMBER OF ORIGINAL B/L: THREE (3)
    CONTAINER: NZLU4212407 / SEAL: NZL124852 / 40'HQ
    GROSS WEIGHT: 12,840.00 KGS
    NET WEIGHT: 12,480.00 KGS
    MEASUREMENT: 60.00 CBM
    FREIGHT & CHARGES:
    SHIPPED ON BOARD DATE: 2026-10-14
    DELIVERY AGENT: VERTEX EXPRESS
    """

    extracted_originals = extract_number_of_originals(bl_sample_text)
    assert extracted_originals == 3, f"Expected 3 originals extracted, got {extracted_originals}"

    # ── 2. WP-1B: Originals Collection - Full-Set Tracking & Incomplete Warning ──
    # Scenario: 2 out of 3 originals received before delivery order
    documents_list = [
        {
            "document_code": "BILL_OF_LADING",
            "document_name": "Original Bill of Lading",
            "is_required": True,
            "status": "received",
            "originals_issued": 3,
            "originals_received_count": 2,
            "original_copies": [
                {"copy_number": 1, "is_received": True, "received_date": "2026-10-25"},
                {"copy_number": 2, "is_received": True, "received_date": "2026-10-26"},
                {"copy_number": 3, "is_received": False, "received_date": None},
            ],
        }
    ]

    finding = check_bl_originals_completeness(documents_list, import_file_id=1, db=None)
    assert finding is not None
    assert finding["code"] == "ORIG_BL_SET_INCOMPLETE"
    assert finding["severity"].upper() == "WARNING"
    assert finding["params"]["received"] == 2
    assert finding["params"]["issued"] == 3

    # If all 3 received -> zero findings
    documents_list[0]["originals_received_count"] = 3
    documents_list[0]["original_copies"][2]["is_received"] = True
    assert check_bl_originals_completeness(documents_list, import_file_id=1, db=None) is None

    # ── 3. WP-1C: PO Line Items - Optional Arabic Description ─────────────────
    # The reference shipment PO lines are entered in English only (description_ar is None)
    mock_po_line = MagicMock()
    mock_po_line.item_code = "YH-808"
    mock_po_line.description_en = "100% Polyester Acoustic Panels 12mm"
    mock_po_line.description_ar = None
    mock_po_line.main_description = None

    # When displayed in Arabic, falls back cleanly to English without throwing AttributeError
    display_ar = display_description(mock_po_line, lang="ar")
    assert display_ar == "100% Polyester Acoustic Panels 12mm"

    # ── 4. WP-1D: EXW with Blank Freight (Warning & Estimated Accrual) ────────
    invoice_data = {
        "invoice_number": "YH20260901-3",
        "incoterms": "EXW",
        "total_amount": 39820.0,
        "acid_number": "5281534391025810014",
    }
    bl_data = {
        "bl_number": "NBCY2609067",
        "freight_payment_term": "",  # Blank freight section
        "acid_number": "5281534391025810014",
        "total_gross_weight": 12840.0,
    }

    # Cross checker detects EXW with blank freight and no invoice -> emits warning
    cross_check_res = cross_check_invoice_vs_bl(
        invoice_data=invoice_data,
        bl_data=bl_data,
        system_data={"has_freight_invoice": False},
    )
    issue_codes = [issue["code"] for issue in cross_check_res["issues"]]
    assert "XCHK_EXW_FREIGHT_BLANK" in issue_codes

    # Accrual sync service: Mock awarded RFQ quote for $2,800 USD from Vertex Express
    mock_db = MagicMock()
    mock_rfq = MagicMock()
    mock_rfq.selected_quotation_id = 77
    mock_rfq.rfq_id = 12

    mock_quote = MagicMock()
    mock_quote.ocean_freight_cost = 2800.0
    mock_quote.currency_code = "USD"
    mock_quote.provider_name = "Vertex Express"

    mock_currency = MagicMock()
    mock_currency.currency_id = 1
    mock_currency.currency_code = "USD"
    mock_rate = MagicMock()
    mock_rate.rate_id = 1
    mock_rate.effective_date = date(2026, 9, 1)
    mock_rate.commercial_rate = 50.0
    mock_rate.customs_rate = 50.0

    def query_side_effect(*args, **kwargs):
        model_cls = args[0] if args else None
        m = MagicMock()
        if "FreightRFQRequest" in str(model_cls):
            m.filter.return_value.order_by.return_value.first.return_value = mock_rfq
        elif "FreightQuotationItem" in str(model_cls):
            m.filter.return_value.first.return_value = mock_quote
        elif "LogisticsServiceInvoice" in str(model_cls):
            m.filter.return_value.count.return_value = 0
        elif "ExchangeRate" in str(model_cls):
            m.filter.return_value.order_by.return_value.first.return_value = (mock_rate, "50.00", "50.00")
        elif "Currency" in str(model_cls):
            m.filter.return_value.first.return_value = mock_currency
        return m

    mock_db.query.side_effect = query_side_effect

    initial_expenses = [
        {"invoice_number": "INV-INSP-01", "category": "Inspection", "amount": 1500.0, "currency": "USD"}
    ]

    # Sync accrual: generates estimated freight line
    accrued_expenses = sync_exw_freight_accrual(
        db=mock_db,
        import_file_id=1,
        incoterm="EXW",
        existing_expenses=initial_expenses,
    )

    assert len(accrued_expenses) == 2
    est_line = next(x for x in accrued_expenses if x.get("invoice_number") == "EST-FRT-ACCRUAL")
    assert est_line["amount"] == 2800.0
    assert est_line["currency"] == "USD"
    assert est_line["is_estimated"] is True

    # Now actual invoice arrives from Vertex Express: "INV-VERTEX-2609"
    actual_invoice_expenses = list(accrued_expenses)
    actual_invoice_expenses.append({
        "invoice_number": "INV-VERTEX-2609",
        "category": "Ocean Freight",
        "amount": 2850.0,
        "currency": "USD",
        "is_estimated": False,
    })

    # Sync again with actual invoice -> automatically purges the estimated accrual
    final_expenses = sync_exw_freight_accrual(
        db=mock_db,
        import_file_id=1,
        incoterm="EXW",
        existing_expenses=actual_invoice_expenses,
    )

    assert not any(x.get("invoice_number") == "EST-FRT-ACCRUAL" for x in final_expenses)
    assert any(x.get("invoice_number") == "INV-VERTEX-2609" for x in final_expenses)
    assert len(final_expenses) == 2  # Inspection + Actual Freight
