"""Read-only reconciliation of an estimate with printed Nafeza evidence."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from modules.smart_document_upload.extractors.nafeza_declaration_extractor import GROUP_CODES

from . import tariff_calculation_service as engine
from .schemas import MultiItemCustomsBreakdown, MultiItemCustomsEstimateRequest

Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]
Code = Annotated[str, Field(pattern=r"^[0-9]{1,4}$")]

# Only codes backed by a known tax mapping may supply observed tax amounts.
_TAX_CODES = {"total_duty_egp": "1", "total_vat_egp": "32", "total_customs_service_fee_egp": "37"}
_OTHER_TAXES = (
    "total_trade_remedy_duty_egp", "total_schedule_tax_egp",
    "total_development_fee_egp", "total_import_fee_egp",
)
_CODE_GROUP = {code: group for group, codes in GROUP_CODES.items() for code in codes}


class NafezaAssessment(BaseModel):
    assessed_cif_egp: Money = Field(gt=0)
    items_taxes_total_egp: Money | None = None
    exempted_duty_egp: Money | None = None
    additional_fees_egp: Money | None = None
    release_total_egp: Money | None = None
    statement_total_egp: Money | None = None
    valuation_adjustment_phrase: str | None = Field(None, max_length=100)
    fee_amounts: dict[Code, Money] = Field(default_factory=dict)
    group_totals_egp: dict[str, Money] = Field(default_factory=dict)


class ComparisonEstimate(MultiItemCustomsEstimateRequest):
    # A historical comparison must not silently use today's tariff or an overridden VAT rate.
    estimate_date: date
    vat_rate_override: None = None


class NafezaComparisonRequest(BaseModel):
    estimate: ComparisonEstimate
    nafeza_assessment_json: NafezaAssessment


class Valuation(BaseModel):
    computed_egp: Decimal
    document_egp: Decimal
    difference_egp: Decimal
    components: dict[str, Decimal]
    valuation_adjustment_phrase: str | None


class TaxComparison(BaseModel):
    computed_egp: Decimal
    at_declared_cif_egp: Decimal
    document_egp: Decimal | None
    base_effect_egp: Decimal
    other_effect_egp: Decimal | None
    difference_egp: Decimal | None


class Reconciliation(BaseModel):
    sum_egp: Decimal | None
    document_egp: Decimal | None
    difference_egp: Decimal | None


class FeeRow(BaseModel):
    code: str
    amount_egp: Decimal
    fee_nature: Literal["REFERENCE", "MANUAL"]
    value_source: Literal["NAFEZA_DOCUMENT", "UNKNOWN"]
    label: str
    group: str | None = None
    line_no: int | None = None


class FeeComparison(BaseModel):
    rows: list[FeeRow]
    groups: dict[str, Reconciliation]
    release: Reconciliation
    statement: Reconciliation
    post_release_egp: Decimal | None
    bridge: Reconciliation
    document_reference_total_egp: Decimal | None
    hypothetical_total_egp: Decimal | None


class NafezaComparison(BaseModel):
    valuation: Valuation
    taxes: dict[str, TaxComparison]
    fees: FeeComparison


def _reconcile(total: Decimal | None, printed: Decimal | None) -> Reconciliation:
    return Reconciliation(
        sum_egp=total, document_egp=printed,
        difference_egp=printed - total if printed is not None and total is not None else None,
    )


def _sum_if_known(*values: Decimal | None) -> Decimal | None:
    total = Decimal("0")
    for value in values:
        if value is None:
            return None
        total += value
    return total


def _compare_taxes(
    computed: MultiItemCustomsBreakdown, declared: MultiItemCustomsBreakdown, doc: NafezaAssessment,
) -> dict[str, TaxComparison]:
    observed = {key: doc.fee_amounts.get(code) for key, code in _TAX_CODES.items()}
    observed.update(dict.fromkeys(_OTHER_TAXES))
    # The exemption is informational. Neither it nor manual inspection is a payable tax.
    observed["exempted_duty_egp"] = doc.exempted_duty_egp
    observed["statutory_taxes_total_egp"] = doc.items_taxes_total_egp
    rows = {}
    for key, printed in observed.items():
        first, second = getattr(computed, key), getattr(declared, key)
        rows[key] = TaxComparison(
            computed_egp=first, at_declared_cif_egp=second, document_egp=printed,
            base_effect_egp=second - first,
            other_effect_egp=printed - second if printed is not None else None,
            difference_egp=printed - first if printed is not None else None,
        )
    return rows


def _fee_rows(computed: MultiItemCustomsBreakdown, doc: NafezaAssessment) -> list[FeeRow]:
    rows = [
        FeeRow(
            code=code, group=_CODE_GROUP.get(code), amount_egp=amount,
            fee_nature="REFERENCE", value_source="NAFEZA_DOCUMENT", label="من نافذة، غير مشتق",
        )
        for code, amount in doc.fee_amounts.items() if code not in _TAX_CODES.values()
    ]
    # Overrides can be echoed by clients. Never infer a verified user edit or add
    # these inputs to any of the document reconciliations.
    for line in computed.lines:
        if line.inspection_fee_egp > 0:
            rows.append(FeeRow(
                code="INSPECTION", amount_egp=line.inspection_fee_egp, line_no=line.line_no,
                fee_nature="MANUAL", value_source="UNKNOWN", label="رسوم فحص مدخلة",
            ))
    if computed.additional_fees_nature == "MANUAL":
        rows.append(FeeRow(
            code="ADDITIONAL", amount_egp=engine._round(computed.additional_fees_egp),
            fee_nature="MANUAL", value_source="UNKNOWN", label="رسوم إضافية مدخلة",
        ))
    return rows


def _compare_fees(computed: MultiItemCustomsBreakdown, doc: NafezaAssessment) -> FeeComparison:
    amounts, printed = doc.fee_amounts, doc.group_totals_egp
    groups = {}
    for group, codes in GROUP_CODES.items():
        values = [amounts[c] for c in codes if c in amounts]
        if values or group in printed:
            groups[group] = _reconcile(sum(values) if values else None, printed.get(group))

    release = _reconcile(
        _sum_if_known(doc.items_taxes_total_egp, doc.additional_fees_egp), doc.release_total_egp,
    )
    statement = _reconcile(sum(amounts.values()) if amounts else None, doc.statement_total_egp)
    # Independent printed subtotals keep a missing agency amount distinct from a real zero.
    post_release = _sum_if_known(printed.get("AUTHORITY"), printed.get("QUARANTINE"))
    bridge = _reconcile(_sum_if_known(doc.release_total_egp, post_release), doc.statement_total_egp)

    reference = hypothetical = None
    if (doc.statement_total_egp is not None and doc.items_taxes_total_egp is not None
            and doc.statement_total_egp >= doc.items_taxes_total_egp):
        reference = doc.statement_total_egp - doc.items_taxes_total_egp
        if all(check.difference_egp == 0 for check in (release, statement, bridge, *groups.values())):
            hypothetical = computed.statutory_taxes_total_egp + reference

    return FeeComparison(
        rows=_fee_rows(computed, doc), groups=groups, release=release, statement=statement,
        post_release_egp=post_release, bridge=bridge, document_reference_total_egp=reference,
        hypothetical_total_egp=hypothetical,
    )


def compare_nafeza_service(db: Session, request: NafezaComparisonRequest) -> NafezaComparison:
    """Compare two calls differing only in CIF, without loading or updating a clearance."""
    doc = request.nafeza_assessment_json
    with db.no_autoflush:
        computed = engine.estimate_multi_item_customs_duty_service(
            db, request.estimate.model_copy(update={"cif_declared_total_egp": None}),
        )
        declared = engine.estimate_multi_item_customs_duty_service(
            db, request.estimate.model_copy(update={"cif_declared_total_egp": doc.assessed_cif_egp}),
        )
    # The engine's FOB includes packaging. Use the rounded line values before allocations.
    goods = sum(line.gross_cif_value_egp - line.allocated_insurance_freight_egp for line in computed.lines)
    return NafezaComparison(
        valuation=Valuation(
            computed_egp=computed.cif_total_egp, document_egp=doc.assessed_cif_egp,
            difference_egp=doc.assessed_cif_egp - computed.cif_total_egp,
            components={
                "goods_egp": goods, "freight_egp": computed.freight_egp,
                "insurance_egp": computed.insurance_egp, "unloading_egp": computed.unloading_egp,
                "packaging_egp": computed.packaging_egp,
            },
            valuation_adjustment_phrase=doc.valuation_adjustment_phrase,
        ),
        taxes=_compare_taxes(computed, declared, doc),
        fees=_compare_fees(computed, doc),
    )
