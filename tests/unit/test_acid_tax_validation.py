"""
Unit Tests for WP-1.8: ACID to Tax-ID Validation
tests/unit/test_acid_tax_validation.py
"""

import os
from unittest.mock import patch
import pytest

from modules.common.acid_rules import (
    validate_acid_importer_tax_match,
    get_acid_tax_mismatch_severity,
)
from modules.cargox.validators import CargoXValidators
from modules.import_documentation.validators import validate_acid_importer_tax_match as doc_validate_acid_tax_match


def test_matching_prefix_passes():
    """Matching 9-digit prefix of 19-digit ACID with tax ID returns None."""
    acid = "1234567890123456789"
    tax_id = "123456789"
    result = validate_acid_importer_tax_match(acid, tax_id)
    assert result is None


def test_mismatch_returns_warning():
    """Mismatch in leading 9 digits returns ACID_TAX_ID_MISMATCH with default WARNING severity."""
    acid = "9876543210123456789"
    tax_id = "123456789"
    result = validate_acid_importer_tax_match(acid, tax_id)

    assert result is not None
    assert result["code"] == "ACID_TAX_ID_MISMATCH"
    assert result["severity"] == "WARNING"
    assert result["acid_prefix"] == "987654321"
    assert result["company_tax_id"] == "123456789"
    assert "987654321" in result["message_en"]
    assert "987654321" in result["message_ar"]


def test_non_19_digit_acid_ignored():
    """Non-19-digit ACID (draft, pending, shorter or longer) returns None."""
    tax_id = "123456789"

    # Short / draft
    assert validate_acid_importer_tax_match("PENDING", tax_id) is None
    assert validate_acid_importer_tax_match("12345", tax_id) is None
    assert validate_acid_importer_tax_match("123456789012345678", tax_id) is None  # 18 digits
    assert validate_acid_importer_tax_match("12345678901234567890", tax_id) is None  # 20 digits


def test_missing_tax_id_no_finding():
    """Missing or empty company tax ID produces no finding."""
    acid = "1234567890123456789"

    assert validate_acid_importer_tax_match(acid, None) is None
    assert validate_acid_importer_tax_match(acid, "") is None
    assert validate_acid_importer_tax_match(acid, "   ") is None
    assert validate_acid_importer_tax_match(None, "123456789") is None


def test_setting_raises_severity():
    """ACID_TAX_ID_MISMATCH_SEVERITY environment setting raises severity to BLOCKING."""
    acid = "9876543210123456789"
    tax_id = "123456789"

    with patch.dict(os.environ, {"ACID_TAX_ID_MISMATCH_SEVERITY": "BLOCKING"}):
        result = validate_acid_importer_tax_match(acid, tax_id)
        assert result is not None
        assert result["code"] == "ACID_TAX_ID_MISMATCH"
        assert result["severity"] == "BLOCKING"


def test_delegated_validators():
    """Verify delegates in cargox and import_documentation modules."""
    acid = "9876543210123456789"
    tax_id = "123456789"

    # CargoXValidators delegate
    res_cargox = CargoXValidators.validate_acid_importer_tax_match(acid, tax_id)
    assert res_cargox is not None
    assert res_cargox["code"] == "ACID_TAX_ID_MISMATCH"

    # import_documentation delegate
    res_doc = doc_validate_acid_tax_match(acid, tax_id)
    assert res_doc is not None
    assert res_doc["code"] == "ACID_TAX_ID_MISMATCH"
