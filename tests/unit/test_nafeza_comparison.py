"""Read-only comparison against anonymized Case B evidence."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from database.database import get_db
from modules.auth.router import get_current_user
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_tariff import tariff_calculation_service
from modules.customs_tariff.router import customs_tariff_router
from modules.smart_document_upload.extractors.nafeza_declaration_extractor import NafezaDeclarationExtractor
from tests.unit.test_case_b_customs_engine import _case_b_request, case_b_db  # noqa: F401
from tests.unit.test_case_b_nafeza_extraction import RELEASE, STATEMENT

PATH = "/api/v1/customs-tariff/compare-nafeza"


def payload(text=RELEASE + STATEMENT):
    return {
        "estimate": _case_b_request(cif_declared_total_egp=Decimal("123")).model_dump(mode="json"),
        "nafeza_assessment_json": NafezaDeclarationExtractor().extract(text)["nafeza_assessment_json"],
    }


@pytest.fixture
def client(case_b_db, monkeypatch):
    app = FastAPI()
    app.include_router(customs_tariff_router)
    app.dependency_overrides[get_db] = lambda: case_b_db
    app.dependency_overrides[get_current_user] = lambda: object()
    monkeypatch.setattr("modules.auth.permissions.resolve_user", lambda *args, **kwargs: object())
    monkeypatch.setattr("modules.auth.permissions.enforce_password_change", lambda *args: None)
    monkeypatch.setattr("modules.auth.permissions.has_user_permission",
                        lambda db, user, permission: permission == "customs_tariff.view")
    with TestClient(app) as test_client:
        yield test_client


def test_two_engine_runs_read_only_with_verified_actuals(client, case_b_db):
    record = CustomsClearanceRecord(
        clearance_code="VERIFIED-B", import_file_id=1, actual_duty_source="NAFEZA_ACTUAL",
        actual_duty_total=Decimal("61682.91"), nafeza_assessment_json={"kept": True},
    )
    case_b_db.add(record)
    case_b_db.commit()
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.strip().upper())

    engine = case_b_db.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with patch.object(tariff_calculation_service, "estimate_multi_item_customs_duty_service",
                          wraps=tariff_calculation_service.estimate_multi_item_customs_duty_service) as estimate:
            response = client.post(PATH, json=payload())
            assert response.status_code == 200, response.text
            assert [call.args[1].cif_declared_total_egp for call in estimate.call_args_list] == [
                None, Decimal("330195"),
            ]
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements and all(s.startswith("SELECT") for s in statements)
    assert all("CUSTOMS_CLEARANCE_RECORDS" not in s for s in statements)
    case_b_db.refresh(record)
    assert record.actual_duty_source == "NAFEZA_ACTUAL"
    assert Decimal(str(record.actual_duty_total)) == Decimal("61682.91")
    assert record.nafeza_assessment_json == {"kept": True}

    data = response.json()
    value = data["valuation"]
    assert Decimal(value["computed_egp"]) == Decimal("319521.20")
    assert Decimal(value["difference_egp"]) == Decimal("10673.80")
    assert Decimal(value["components"]["goods_egp"]) == Decimal("302331.71")
    assert Decimal(value["components"]["freight_egp"]) == Decimal("12239.49")
    assert value["valuation_adjustment_phrase"] == "بعد تعديل التثمين"
    taxes = data["taxes"]
    for key, expected in {
        "total_duty_egp": ("0", "0", "0"),
        "total_vat_egp": ("44732.97", "46227.30", "1494.33"),
        "total_customs_service_fee_egp": ("3195.21", "3301.95", "106.74"),
        "statutory_taxes_total_egp": ("47928.18", "49529.25", "1601.07"),
        "exempted_duty_egp": ("191712.72", "198117", "6404.28"),
    }.items():
        row = taxes[key]
        assert tuple(Decimal(row[k]) for k in ("computed_egp", "at_declared_cif_egp", "base_effect_egp")) == tuple(map(Decimal, expected))
        assert Decimal(row["other_effect_egp"]) == 0
        assert Decimal(row["difference_egp"]) == Decimal(expected[2])
    assert taxes["total_trade_remedy_duty_egp"]["document_egp"] is None
    assert taxes["total_trade_remedy_duty_egp"]["other_effect_egp"] is None

    fees = data["fees"]
    assert len(fees["rows"]) == 23
    assert all(row["value_source"] == "NAFEZA_DOCUMENT" and row["fee_nature"] == "REFERENCE"
               and row["label"] == "من نافذة، غير مشتق" and "difference_egp" not in row
               for row in fees["rows"])
    assert len(fees["groups"]) == 7
    assert all(Decimal(group["difference_egp"]) == 0 for group in fees["groups"].values())
    assert Decimal(fees["groups"]["SALES"]["sum_egp"]) == Decimal("46327.30")
    assert Decimal(fees["release"]["sum_egp"]) == Decimal("56042.61")
    assert Decimal(fees["post_release_egp"]) == Decimal("5640.30")
    assert Decimal(fees["statement"]["sum_egp"]) == Decimal("61682.91")
    assert Decimal(fees["bridge"]["difference_egp"]) == 0
    assert Decimal(fees["document_reference_total_egp"]) == Decimal("12153.66")
    assert Decimal(fees["hypothetical_total_egp"]) == Decimal("60081.84")


def test_manual_overrides_and_inspection_never_added_to_document(client):
    body = payload()
    body["estimate"]["additional_fees_egp"] = "750"
    body["estimate"]["lines"][0]["inspection_fee_egp"] = "80"
    body["nafeza_assessment_json"]["fee_amounts"]["32"] += 2
    body["nafeza_assessment_json"]["items_taxes_total_egp"] += 2
    response = client.post(PATH, json=body)
    assert response.status_code == 200
    data = response.json()
    total = data["taxes"]["statutory_taxes_total_egp"]
    assert Decimal(total["base_effect_egp"]) == Decimal("1601.07")
    assert Decimal(total["other_effect_egp"]) == 2
    assert Decimal(total["difference_egp"]) == Decimal("1603.07")
    fees = data["fees"]
    manual = [r for r in fees["rows"] if r["fee_nature"] == "MANUAL"]
    assert {r["code"]: Decimal(r["amount_egp"]) for r in manual} == {
        "INSPECTION": Decimal("80"), "ADDITIONAL": Decimal("750"),
    }
    assert all(r["value_source"] == "UNKNOWN" for r in manual)
    assert Decimal(fees["groups"]["SALES"]["difference_egp"]) == -2
    assert Decimal(fees["statement"]["difference_egp"]) == -2
    assert Decimal(fees["release"]["difference_egp"]) == -2
    assert fees["hypothetical_total_egp"] is None


def test_partial_document_does_not_turn_unknowns_into_zero(client):
    response = client.post(PATH, json=payload(RELEASE + "[1] ضريبة الوارد 0.00"))
    assert response.status_code == 200
    data = response.json()
    assert Decimal(data["taxes"]["total_duty_egp"]["document_egp"]) == 0
    assert data["taxes"]["total_vat_egp"]["difference_egp"] is None
    assert data["fees"]["bridge"]["difference_egp"] is None
    assert data["fees"]["post_release_egp"] is None
    assert data["fees"]["hypothetical_total_egp"] is None


def test_view_permission_and_positive_assessed_value_required(client, monkeypatch):
    for value in (None, 0, -1):
        body = payload()
        body["nafeza_assessment_json"]["assessed_cif_egp"] = value
        assert client.post(PATH, json=body).status_code == 422
    monkeypatch.setattr("modules.auth.permissions.has_user_permission", lambda *args: False)
    assert client.post(PATH, json=payload()).status_code == 403
