"""TDD tests for A7: real document date validation replacing date_ok=True."""
from datetime import date
from modules.smart_document_upload.cross_checker import cross_check_invoice_vs_bl


REF_DATE = date(2026, 11, 24)


def _date_row(res):
    return next(r for r in res["audit_matrix"] if r["check_code"] == "CHK_DATES")


def test_a7_valid_past_iso_dates_pass():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "2026-10-14", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "PASS"
    assert row["severity"] == "NONE"


def test_a7_unparseable_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "NOT-A-DATE"},
        {"acid_number": "1" * 19, "bl_date": "2026-10-14", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "WARNING"
    assert row["severity"] == "WARNING"
    assert len(res["warnings"]) >= 1


def test_a7_ambiguous_and_future_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "05-12-2026", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "WARNING"
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_AMBIGUOUS" in codes
    assert "DATE_IN_FUTURE" in codes


def test_a7_unambiguous_day_gt_12_future_no_ambiguity():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "25/11/2026", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_AMBIGUOUS" not in codes
    assert "DATE_IN_FUTURE" in codes
    assert _date_row(res)["status"] == "WARNING"


def test_a7_draft_bl_future_date_is_info_not_warning():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "2026-12-05", "bl_status": "DRAFT"},
        reference_date=REF_DATE,
    )
    future_issues = [i for i in res["issues"] if i["code"] == "DATE_IN_FUTURE"]
    assert len(future_issues) >= 1
    assert all(i["severity"] == "info" for i in future_issues)
    assert _date_row(res)["severity"] == "INFO"


def test_a7_invoice_after_shipping_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-20"},
        {"acid_number": "1" * 19, "bl_date": "2026-10-14", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    assert _date_row(res)["status"] == "WARNING"
    assert len(res["warnings"]) >= 1
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_SEQUENCE_INVOICE_AFTER_BL" in codes


def test_a7_ambiguous_invoice_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "03/04/2026"},
        {"acid_number": "1" * 19, "bl_date": "2026-05-01", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "WARNING"
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_AMBIGUOUS" in codes


def test_a7_packing_list_after_shipping_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "2026-10-14", "bl_status": "FINAL"},
        packing_list_data={"packing_date": "2026-10-18"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "WARNING"
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_SEQUENCE_PL_AFTER_BL" in codes


def test_a7_unparseable_bl_date_warns():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "invoice_date": "2026-10-10"},
        {"acid_number": "1" * 19, "bl_date": "NOT-A-BL-DATE", "bl_status": "FINAL"},
        reference_date=REF_DATE,
    )
    row = _date_row(res)
    assert row["status"] == "WARNING"
    codes = {i["code"] for i in res["issues"]}
    assert "DATE_UNPARSEABLE" in codes
