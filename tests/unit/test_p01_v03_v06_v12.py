"""Synthetic unit tests for P01 runtime safety fixes: V03, V06, V12."""

from types import SimpleNamespace

import pytest

from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT
from modules.financial_settlement import actual_settlement_service as settlement_svc


# ---------------------------------------------------------------------------
# V03: IMPORTER_PAYS_FREIGHT import in actual_settlement_service (CLO-02)
# ---------------------------------------------------------------------------

def _make_stub_sim(*, freight_status: str, total_freight_egp: float, incoterm: str):
    return SimpleNamespace(
        freight_status=freight_status,
        total_freight_egp=total_freight_egp,
        incoterm=incoterm,
        total_fob_egp=100000.0,
        total_insurance_egp=0.0,
        total_customs_and_taxes_egp=0.0,
        total_customs_duty_egp=0.0,
        total_vat_and_fees_egp=0.0,
        total_clearance_and_port_egp=0.0,
        total_inland_transport_egp=0.0,
        total_other_expenses_egp=0.0,
        total_expenses_egp=total_freight_egp,
        total_landed_cost_egp=100000.0 + total_freight_egp,
        average_markup_factor=1.0,
        items_breakdown=[],
    )


def _run_clo02_with_sim(monkeypatch, sim, *, agg_freight_status: str, incoterm_code: str):
    imp = SimpleNamespace(
        import_file_id=99,
        import_file_code="IMP-V03-001",
        supplier_name="Test Supplier",
        incoterm_code=incoterm_code,
        estimated_cost=0.0,
        file_opening_date=None,
        hs_code="",
        shipment_mode="SEA",
    )
    agg = SimpleNamespace(
        messages=[],
        invoices=[],
        currency="USD",
        exchange_rate=50.0,
        freight_status=agg_freight_status,
    )

    monkeypatch.setattr(settlement_svc, "require_active", lambda *args, **kwargs: imp)
    monkeypatch.setattr(settlement_svc, "get_float_parameter", lambda *args, **kwargs: 0.0)
    monkeypatch.setattr(settlement_svc, "SettlementFx", lambda *args, **kwargs: object())
    monkeypatch.setattr(settlement_svc, "simulate_estimated_landed_cost_service", lambda *args, **kwargs: sim)
    monkeypatch.setattr(settlement_svc, "aggregate_shipment_invoices_service", lambda *args, **kwargs: agg)
    monkeypatch.setattr(settlement_svc, "file_po_line_shares", lambda *args, **kwargs: [])

    response, _ = settlement_svc._calculate_actual_landed_cost(db=None, import_file_id=99)
    return response


@pytest.mark.parametrize(
    "freight_status,total_freight_egp,incoterm,expected_est_freight",
    [
        # NOT_APPLICABLE on exporter-pays incoterm -> numeric 0.0, no NameError
        ("NOT_APPLICABLE", 0.0, "CIF", 0.0),
        # Non-MISSING status with zero freight on importer-pays incoterm -> None (no estimate)
        ("CONFIRMED", 0.0, "FOB", None),
        # Explicit MISSING status always yields None even for CIF
        ("MISSING", 0.0, "CIF", None),
        # Non-zero estimated freight on importer-pays incoterm -> preserved
        ("CONFIRMED", 2500.0, "FOB", 2500.0),
    ],
)
def test_v03_clo02_importer_pays_freight_no_name_error(
    monkeypatch,
    freight_status,
    total_freight_egp,
    incoterm,
    expected_est_freight,
):
    assert settlement_svc.IMPORTER_PAYS_FREIGHT is IMPORTER_PAYS_FREIGHT
    sim = _make_stub_sim(
        freight_status=freight_status,
        total_freight_egp=total_freight_egp,
        incoterm=incoterm,
    )
    res = _run_clo02_with_sim(
        monkeypatch,
        sim,
        agg_freight_status=freight_status,
        incoterm_code=incoterm,
    )
    freight_cat = next(c for c in res.categories_breakdown if c.category == "Freight")
    assert freight_cat.estimated_egp == expected_est_freight
