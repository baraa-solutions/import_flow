"""TDD tests for A4 (zero-tolerance document weights) and A5 (line-item weight sum)."""
from modules.import_documentation.ai_reconciliation_matcher import match_invoice_with_bl
from modules.smart_document_upload.cross_checker import cross_check_invoice_vs_bl


def _weight_row_xchk(res):
    return next(r for r in res["comparison_matrix"] if r["check_code"] == "CHK_GROSS_WEIGHT")


def _weight_row_ibl(res):
    return next(r for r in res["comparison_matrix"] if r["item_code"] == "CHK_GROSS_WEIGHT")


def test_a4_formatted_equal_weights_pass():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.28},
        {"acid_number": "1" * 19, "total_gross_weight_kg": "4,197.28 KG"},
    )
    row = _weight_row_xchk(res)
    assert row["status"] == "PASS"
    assert row["severity"] == "NONE"

    ibl = match_invoice_with_bl(
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.28},
        {"acid_number": "1" * 19, "total_gross_weight_kg": "4,197.28 KG"},
    )
    ibl_row = _weight_row_ibl(ibl)
    assert ibl_row["match_status"] == "MATCH"
    assert ibl_row["severity"] == "NONE"


def test_a4_small_weight_difference_zero_tolerance_both_engines():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.28},
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.38},
    )
    row = _weight_row_xchk(res)
    assert row["status"] == "WARNING"
    assert row["severity"] == "WARNING"
    assert any(i["code"] == "WEIGHT_DIFF" for i in res["issues"])
    joined_warnings = " ".join(res["warnings"])
    assert "4197.28" in joined_warnings
    assert "4197.38" in joined_warnings
    assert "0.1" in joined_warnings

    ibl = match_invoice_with_bl(
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.28},
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.38},
    )
    ibl_row = _weight_row_ibl(ibl)
    assert ibl_row["severity"] == "WARNING"
    assert ibl_row["warning_code"] == "WEIGHT_DIFF"
    assert "4197.28" in ibl_row["details"]
    assert "4197.38" in ibl_row["details"]
    assert "0.1" in ibl_row["details"]


def test_a4_tiny_weight_diff_not_swallowed_by_rounding():
    res = cross_check_invoice_vs_bl(
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4000.00},
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4000.01},
    )
    assert any(i["code"] == "WEIGHT_DIFF" and i["severity"] == "warning" for i in res["issues"])


def test_a5_invoice_line_weights_sum_mismatch_warns():
    tarkett_inv = {
        "acid_number": "1" * 19,
        "total_gross_weight_kg": "4,197.28",
        "items": [
            {"gross_weight_kg": 31.77},
            {"gross_weight_kg": 2478.75},
            {"gross_weight_kg": 1637.76},
            {"gross_weight_kg": 49.10},
        ],
    }
    res = cross_check_invoice_vs_bl(
        tarkett_inv,
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.38},
    )
    assert any(r["check_code"] == "CHK_LINE_WEIGHT_SUM" and r["status"] == "WARNING" for r in res["comparison_matrix"])

    ibl = match_invoice_with_bl(
        tarkett_inv,
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.38},
    )
    assert any(r["item_code"] == "CHK_LINE_WEIGHT_SUM" and r["severity"] == "WARNING" for r in ibl["comparison_matrix"])


def test_a5_matching_line_weights_sum_passes():
    inv = {
        "acid_number": "1" * 19,
        "total_gross_weight_kg": 4197.38,
        "items": [
            {"gross_weight_kg": 31.77},
            {"gross_weight_kg": 2478.75},
            {"gross_weight_kg": 1637.76},
            {"gross_weight_kg": 49.10},
        ],
    }
    res = cross_check_invoice_vs_bl(
        inv,
        {"acid_number": "1" * 19, "total_gross_weight_kg": 4197.38},
    )
    line_rows = [r for r in res["comparison_matrix"] if r["check_code"] == "CHK_LINE_WEIGHT_SUM"]
    if line_rows:
        assert line_rows[0]["status"] == "PASS"
