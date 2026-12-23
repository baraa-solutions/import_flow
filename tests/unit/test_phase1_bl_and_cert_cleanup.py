"""Phase 1 — Item 5: Unify B/L parser keys and remove hardcoded fake defaults from cert extractors (synthetic only)."""
import pytest
from unittest.mock import patch

from modules.smart_document_upload.extractors.cargo_shipping import CargoShippingExtractor
from modules.smart_document_upload.extractors.other_extractors import (
    COOCertificateExtractor,
    InspectionCertificateExtractor,
)


def test_cargo_shipping_reads_ai_bl_parser_canonical_keys():
    fake_bl_parsed = {
        "draft_bl_number": "SYNBL0000123",
        "booking_no": "SYNBK999",
        "importer_tax_id": "900000001",
        "pol": "SYNTHETIC PORT A",
        "pod": "SYNTHETIC PORT B",
        "total_gross_weight_kg": 1234.5,
        "total_net_weight_kg": 1100.0,
        "measurement_cbm": 18.75,
        "shipper": "Synthetic Shipper SA",
        "consignee": "Synthetic Consignee LLC",
    }
    ex = CargoShippingExtractor()
    with patch("modules.import_documentation.ai_document_parser._heuristic_multi_carrier_extractor", return_value=fake_bl_parsed):
        res = ex.extract("Bill of Lading SYNBL0000123", {})
    assert res["bl_number"] == "SYNBL0000123"
    assert res["booking_no"] == "SYNBK999"
    assert res["importer_tax_id"] == "900000001"
    assert res["loading_port"] == "SYNTHETIC PORT A"
    assert res["discharge_port"] == "SYNTHETIC PORT B"
    assert res["total_gross_weight_kg"] == pytest.approx(1234.5)
    assert res["total_net_weight_kg"] == pytest.approx(1100.0)
    assert res["total_cbm"] == pytest.approx(18.75)


def test_inspection_certificate_extractor_returns_none_not_hardcoded_defaults():
    ex = InspectionCertificateExtractor()
    res = ex.extract("Empty unparseable note without certificate metadata.", {})
    assert res["inspection_agency"] is None
    assert res["certificate_number"] is None
    assert res["importer_name"] is None
    assert res["exporter_name"] is None
    assert res["standard_specification"] is None
    assert res["country_of_origin"] is None
    assert res["port_of_entry"] is None
    assert res["result"] is None
    assert res["remarks"] is None


def test_coo_certificate_extractor_no_hardcoded_issue_date_or_standard_origin():
    ex = COOCertificateExtractor()
    res_eur = ex.extract("MOVEMENT CERTIFICATE EUR.1 No SYN0001", {})
    assert res_eur["issue_date"] != "2026-08-11"
    res_std = ex.extract("GENERIC ORIGIN STATEMENT", {})
    assert res_std["origin_country"] != "Standard"
