"""
Unit tests for ACID to Tax-ID Validation (WP-1.8)
tests/unit/test_acid_rules.py
"""

from __future__ import annotations

import os
from unittest.mock import patch
import pytest

from modules.common.acid_rules import (
    get_acid_tax_mismatch_severity,
    validate_acid_importer_tax_match,
)
from modules.cargox.validators import CargoXValidators
from modules.import_documentation.validators import (
    validate_acid_importer_tax_match as doc_validate_acid_tax_match,
)


def test_matching_prefix_passes():
    """Matching 9-digit prefix of a 19-digit ACID with tax ID returns None."""
    acid = "1234567890123456789"
    tax_id = "123456789"
    result = validate_acid_importer_tax_match(acid, tax_id)
    assert result is None


def test_matching_prefix_with_formatting_and_hyphens():
    """Sanitizes hyphens, spaces, and punctuation in both ACID and Tax ID."""
    acid = " 123-456-789-0123-456789 "
    tax_id = " 123-456-789 "
    result = validate_acid_importer_tax_match(acid, tax_id)
    assert result is None


def test_arabic_indic_digits_normalized():
    """Arabic-Indic and Persian digits are normalized to ASCII digits before validation."""
    # Arabic-Indic ACID with ASCII tax ID
    acid_ar = "٥٢٨١٥٣٤٣٩١٠٢٥٨١٠٠١٤"
    tax_id_en = "528153439"
    assert validate_acid_importer_tax_match(acid_ar, tax_id_en) is None

    # ASCII ACID with Arabic-Indic tax ID
    acid_en = "5281534391025810014"
    tax_id_ar = "٥٢٨١٥٣٤٣٩"
    assert validate_acid_importer_tax_match(acid_en, tax_id_ar) is None

    # Both Arabic-Indic digits mismatch
    tax_mismatch_ar = "٧٠٠٠١٢٠١٢"
    res_mismatch = validate_acid_importer_tax_match(acid_ar, tax_mismatch_ar)
    assert res_mismatch is not None
    assert res_mismatch["code"] == "ACID_TAX_ID_MISMATCH"
    assert res_mismatch["severity"] == "WARNING"
    assert res_mismatch["acid_prefix"] == "528153439"
    assert res_mismatch["company_tax_id"] == "700012012"


def test_reference_shipment_contract():
    """
    Reference shipment test:
    ACID 5281534391025810014 vs 528153439 passes (returns None).
    ACID 5281534391025810014 vs 700012012 fails (returns WARNING finding).
    """
    ref_acid = "5281534391025810014"
    matching_tax = "528153439"
    mismatch_tax = "700012012"

    assert validate_acid_importer_tax_match(ref_acid, matching_tax) is None

    finding = validate_acid_importer_tax_match(ref_acid, mismatch_tax)
    assert finding is not None
    assert finding["code"] == "ACID_TAX_ID_MISMATCH"
    assert finding["severity"] == "WARNING"
    assert finding["acid_prefix"] == "528153439"
    assert finding["company_tax_id"] == "700012012"


def test_mismatch_warns_with_default_warning_severity():
    """Mismatch in leading 9 digits returns ACID_TAX_ID_MISMATCH with default WARNING severity."""
    acid = "9876543210123456789"
    tax_id = "123456789"
    result = validate_acid_importer_tax_match(acid, tax_id)

    assert result is not None
    assert result["code"] == "ACID_TAX_ID_MISMATCH"
    assert result["severity"] == "WARNING"
    assert result["acid_prefix"] == "987654321"
    assert result["company_tax_id"] == "123456789"
    assert result["params"]["acid"] == "9876543210123456789"
    assert result["params"]["acid_prefix"] == "987654321"
    assert result["params"]["company_tax_id"] == "123456789"
    assert "987654321" in result["message_en"]
    assert "123456789" in result["message_en"]
    assert "987654321" in result["message_ar"]
    assert "123456789" in result["message_ar"]


def test_non_19_digit_acid_ignored():
    """Non-19-digit ACID strings are ignored (handled by standard ACID format regex)."""
    tax_id = "123456789"

    # Pending, drafts, short or long strings
    assert validate_acid_importer_tax_match(None, tax_id) is None
    assert validate_acid_importer_tax_match("", tax_id) is None
    assert validate_acid_importer_tax_match("PENDING", tax_id) is None
    assert validate_acid_importer_tax_match("DRAFT_ACID_123", tax_id) is None
    assert validate_acid_importer_tax_match("12345", tax_id) is None
    assert validate_acid_importer_tax_match("123456789012345678", tax_id) is None  # 18 digits
    assert validate_acid_importer_tax_match("12345678901234567890", tax_id) is None  # 20 digits


def test_missing_tax_id_produces_no_finding():
    """Missing or empty company_tax_id produces no blocking finding (returns None)."""
    acid = "1234567890123456789"

    assert validate_acid_importer_tax_match(acid, None) is None
    assert validate_acid_importer_tax_match(acid, "") is None
    assert validate_acid_importer_tax_match(acid, "   ") is None
    assert validate_acid_importer_tax_match(acid, "---") is None


def test_enforce_blocking_true_raises_severity():
    """enforce_blocking=True raises finding severity to BLOCKING."""
    acid = "9876543210123456789"
    tax_id = "123456789"

    # Default is WARNING
    res_default = validate_acid_importer_tax_match(acid, tax_id, enforce_blocking=False)
    assert res_default is not None
    assert res_default["severity"] == "WARNING"

    # Enforce blocking raises to BLOCKING
    res_blocked = validate_acid_importer_tax_match(acid, tax_id, enforce_blocking=True)
    assert res_blocked is not None
    assert res_blocked["code"] == "ACID_TAX_ID_MISMATCH"
    assert res_blocked["severity"] == "BLOCKING"


def test_env_var_raises_severity():
    """ACID_TAX_ID_MISMATCH_SEVERITY environment setting raises severity to BLOCKING."""
    acid = "9876543210123456789"
    tax_id = "123456789"

    with patch.dict(os.environ, {"ACID_TAX_ID_MISMATCH_SEVERITY": "BLOCKING"}):
        result = validate_acid_importer_tax_match(acid, tax_id)
        assert result is not None
        assert result["code"] == "ACID_TAX_ID_MISMATCH"
        assert result["severity"] == "BLOCKING"


def test_cargox_validator_delegate():
    """Verify CargoXValidators.validate_acid_importer_tax_match delegate."""
    acid_match = "1234567890123456789"
    acid_mismatch = "9876543210123456789"
    tax_id = "123456789"

    # Matching passes
    assert CargoXValidators.validate_acid_importer_tax_match(acid_match, tax_id) is None

    # Mismatch warns by default
    res_warn = CargoXValidators.validate_acid_importer_tax_match(acid_mismatch, tax_id)
    assert res_warn is not None
    assert res_warn["code"] == "ACID_TAX_ID_MISMATCH"
    assert res_warn["severity"] == "WARNING"

    # Mismatch with enforce_blocking=True
    res_block = CargoXValidators.validate_acid_importer_tax_match(
        acid_mismatch, tax_id, enforce_blocking=True
    )
    assert res_block is not None
    assert res_block["severity"] == "BLOCKING"


def test_import_documentation_validator_delegate():
    """Verify modules.import_documentation.validators.validate_acid_importer_tax_match delegate."""
    acid_match = "1234567890123456789"
    acid_mismatch = "9876543210123456789"
    tax_id = "123456789"

    # Matching passes
    assert doc_validate_acid_tax_match(acid_match, tax_id) is None

    # Mismatch warns by default
    res_warn = doc_validate_acid_tax_match(acid_mismatch, tax_id)
    assert res_warn is not None
    assert res_warn["code"] == "ACID_TAX_ID_MISMATCH"
    assert res_warn["severity"] == "WARNING"

    # Mismatch with enforce_blocking=True
    res_block = doc_validate_acid_tax_match(acid_mismatch, tax_id, enforce_blocking=True)
    assert res_block is not None
    assert res_block["severity"] == "BLOCKING"
