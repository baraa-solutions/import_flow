"""Phase 1B-05: Remove origin/container defaults & block preferential exemption on conflict (synthetic data)."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

from modules.customs_tariff.schemas import MultiItemCustomsEstimateLine, OriginDutyCheckRequest
from modules.customs_tariff.tariff_agreements_service import evaluate_duty_by_origin_and_document_service
from modules.smart_document_upload.extractors.cargo_shipping import CargoShippingExtractor
from modules.smart_document_upload.extractors.other_extractors import COOCertificateExtractor


def test_eur1_without_printed_origin_does_not_default_to_eu():
    ex = COOCertificateExtractor()
    with patch(
        "modules.import_documentation.ai_document_parser.extract_eur1_certificate_text",
        return_value={"certificate_number": "EUR1-SYN-01"},
    ):
        res = ex.extract("EUR.1 MOVEMENT CERTIFICATE\nCert No: EUR1-SYN-01\n", {})
    assert res["origin_country"] is None
    assert res["country_of_origin"] is None


def test_ccpit_without_printed_china_does_not_default_to_china_or_egypt():
    ex = COOCertificateExtractor()
    with patch(
        "modules.import_documentation.ai_document_parser.extract_coo_china_ccpit_text",
        return_value={"certificate_number": "26C123456/01"},
    ):
        res = ex.extract("26C123456/01\nInvoice: SYN-1\n", {})
    assert res["origin_country"] is None
    assert res["destination_country"] is None


def test_eur1_with_non_preferential_declaration_blocks_exemption():
    ex = COOCertificateExtractor()
    with patch(
        "modules.import_documentation.ai_document_parser.extract_eur1_certificate_text",
        return_value={"certificate_number": "EUR1-SYN-CONFLICT", "origin_country": "DE"},
    ):
        res = ex.extract(
            "EUR.1 MOVEMENT CERTIFICATE\nRemarks: Non preferential origin declared on invoice.\n",
            {},
        )
    assert res["has_non_preferential_origin"] is True
    assert res["preferential_exemption_blocked"] is True
    assert res["requires_review"] is True


def test_cargo_shipping_does_not_invent_40hc_or_20gp():
    ex = CargoShippingExtractor()
    containers = ex._extract_containers(
        {"containers": [{"container_no": "MSCU1234567"}]},
        text="Container: MSCU1234567",
    )
    assert len(containers) == 1
    assert containers[0]["container_type"] is None

    fallback = ex._extract_containers({}, text="B/L MSCU7654321 no size printed")
    assert len(fallback) == 1
    assert fallback[0]["container_type"] is None


def test_origin_duty_check_blocks_preferential_exemption_on_conflict():
    fake_tariff = MagicMock()
    fake_tariff.customs_duty_rate = Decimal("10.00")
    fake_ag = MagicMock()
    fake_ag.agreement_name = "EU-Egypt Association"
    fake_ag.publication_notice = "Circular 2026"
    fake_ag.required_document = "EUR.1"
    fake_ag.reduction_type = "full_duty_exemption"
    fake_ag.preferential_duty_rate = Decimal("0.00")
    fake_ag.reduction_percentage = Decimal("100.00")

    req = OriginDutyCheckRequest(
        hs_code="84158200",
        origin_country="DE",
        has_preferential_document=True,
        has_non_preferential_origin=True,
        preferential_exemption_blocked=True,
    )
    with (
        patch("modules.customs_tariff.tariff_agreements_service.repository.get_active_tariff_on_date", return_value=fake_tariff),
        patch("modules.customs_tariff.tariff_agreements_service.repository.get_tariff_by_hs_code", return_value=fake_tariff),
        patch("modules.customs_tariff.tariff_agreements_service.repository.get_agreements_by_hs_code", return_value=[fake_ag]),
    ):
        resp = evaluate_duty_by_origin_and_document_service(MagicMock(), req)

    assert resp.effective_duty_rate == Decimal("10.00")
    assert resp.document_verified is False
    assert resp.applied_agreement_name is None
    assert "غير تفضيلي" in resp.warning_note


def test_customs_line_schema_preserves_non_preferential_block_flags():
    line = MultiItemCustomsEstimateLine(
        line_no=1,
        hs_code="84158200",
        value_fc=Decimal("1000.00"),
        origin_country="DE",
        is_exemption_conditions_met=True,
        has_non_preferential_origin=True,
        preferential_exemption_blocked=True,
    )
    assert line.has_non_preferential_origin is True
    assert line.preferential_exemption_blocked is True
