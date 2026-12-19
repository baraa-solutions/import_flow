"""Anonymized excerpts from the preliminary release and unified fee statement."""

import json

from modules.smart_document_upload.extractors.nafeza_declaration_extractor import (
    NafezaDeclarationExtractor,
)


RELEASE = """إفراج مبدئي
نوع التعاقد بعد تعديل التثمين EXFACTORY
القيمة المقر عنها: 330,195.00
ضريبة الوارد: 0.00
إجمالي ضرائب البنود: 49,529.25
رسوم معفاة: 198,117.00
رسوم إضافية: 6,513.36
قطعي: 56,042.61
رسوم الهيئة وفحص وم82: 0.00
"""

STATEMENT = """تفاصيل استمارة الرسوم الموحدة
تحصيل جمرك: 716.50
[60] دمغة 4.50
[74] خدمات 20
[107] تنمية محررات 2
[250] طباعة 55
[1] ضريبة الوارد 0.00
[798] نموذج 19 35
[3] مصاريف إدارية 600
رسم مستخلص: 50
[77] مهن حرة 50
ض.مبيعات: 46,327.30
[232] تحت حساب قيمة مضافة 100
[32] ضريبة القيمة المضافة 46,227.30
أ.ت.ص: 3,301.95
[37] أ.ت.ص 3,301.95
رسوم النافذة الموحدة: 5,646.86
[397] صندوق الشهداء 5
[390] خدمات جمركية 1,090
[392] خدمات معلوماتية 3,859
[394] ضريبة خدمات نافذة 692.86
رسوم الهيئة: 5,520.30
[936] 210
[935] 17.30
[1010] 5
[988] 5,250
[993] 2
[965] 30
[937] 1
[835] 5
حجر زراعي: 120
[941] 50
[960] 10
[961] 60
إجمالي المبلغ المسدد بنافذة: 61,682.91
"""


def test_release_assessment_has_printed_totals_without_inventing_statement():
    data = NafezaDeclarationExtractor().extract(RELEASE)["nafeza_assessment_json"]
    assert data["assessed_cif_egp"] == 330195
    assert data["items_taxes_total_egp"] == 49529.25
    assert data["exempted_duty_egp"] == 198117
    assert data["additional_fees_egp"] == 6513.36
    assert data["release_total_egp"] == 56042.61
    assert data["valuation_adjustment_phrase"] == "بعد تعديل التثمين"
    assert data["statement_total_egp"] is None
    assert data["fee_amounts"] == {}


def test_unified_fees_preserve_codes_and_explicit_group_totals():
    result = NafezaDeclarationExtractor().extract(STATEMENT)
    data = result["nafeza_assessment_json"]
    assert data["assessed_cif_egp"] is None
    assert data["valuation_adjustment_phrase"] is None
    assert data["statement_total_egp"] == 61682.91
    assert data["fee_amounts"]["1"] == 0
    assert len(data["fee_amounts"]) == 26
    for code, amount in {
        "936": 210, "935": 17.30, "1010": 5, "988": 5250, "993": 2, "965": 30,
        "937": 1, "835": 5, "941": 50, "960": 10, "961": 60,
    }.items():
        assert data["fee_amounts"][code] == amount
        assert result["financial_codes_breakdown"][code]["amount"] == amount
    assert data["group_totals_egp"] == {
        "CUSTOMS": 716.50, "BROKER": 50, "SALES": 46327.30, "PROFIT": 3301.95,
        "WINDOW": 5646.86, "AUTHORITY": 5520.30, "QUARANTINE": 120,
    }


def test_combined_extraction_round_trips_in_existing_clearance_json(db_session):
    from modules.customs_clearance.schemas import CustomsClearanceCreate
    from modules.customs_clearance.service import create_customs_clearance_service
    from modules.import_files.model import ImportFile

    case = ImportFile(import_file_code="CASE-B", company_name="Sample", supplier_name="Vendor")
    db_session.add(case)
    db_session.flush()
    data = NafezaDeclarationExtractor().extract(RELEASE + STATEMENT)["nafeza_assessment_json"]
    record = create_customs_clearance_service(db_session, CustomsClearanceCreate(
        import_file_id=case.import_file_id, nafeza_assessment_json=data,
    ))
    db_session.refresh(record)
    assert record.nafeza_assessment_json == json.loads(json.dumps(data))
    assert data["release_total_egp"] == 56042.61
    assert data["fee_amounts"]["32"] == 46227.30


def test_missing_printed_total_is_unknown_even_when_legacy_total_is_inferred():
    result = NafezaDeclarationExtractor().extract(
        "الرسوم المعفاة: ٠٫٠٠\nالقيمة المقر عنها: ٣٣٠٬١٩٥٫٠٠\n[٩٤١] رسم ٥٠\n[٩٦١]: ٠"
    )
    data = result["nafeza_assessment_json"]
    assert data["assessed_cif_egp"] == 330195
    assert data["exempted_duty_egp"] == 0
    assert data["fee_amounts"] == {"941": 50, "961": 0}
    assert data["statement_total_egp"] is None
    assert data["release_total_egp"] is None
    assert data["items_taxes_total_egp"] is None
    assert data["additional_fees_egp"] is None
    assert result["total_paid_nafeza"] == 50
