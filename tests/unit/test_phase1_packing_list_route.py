"""Phase 1 — Item 4: Enable /parse/packing-list module aliases (synthetic data only)."""
from modules.smart_document_upload.validators import SUPPORTED_MODULES, validate_module_name
from modules.smart_document_upload.schemas import SUPPORTED_MODULES as SCHEMA_MODULES
from modules.smart_document_upload.service import _EXTRACTOR_MAP


def test_packing_list_aliases_registered_and_accepted():
    for alias in ("packing-list", "packing_list", "packing", "packing-and-weight-list"):
        assert alias in SUPPORTED_MODULES
        assert alias in SCHEMA_MODULES
        assert alias in _EXTRACTOR_MAP
        validate_module_name(alias)  # must NOT raise 422


def test_packing_list_parse_text_returns_structured_output(db_session):
    from modules.smart_document_upload.service import parse_raw_text_directly

    sample_pl = (
        "PACKING LIST\n"
        "Packing List No: SYN-PL-001\n"
        "Total Packages: 5\n"
        "Gross Weight: 120.5 KG\n"
        "Net Weight: 100.0 KG\n"
    )
    res = parse_raw_text_directly(db_session, "packing-list", sample_pl, save_session=False)
    assert res["module_name"] == "packing-list"
    assert res["extraction_status"] in ("SUCCESS", "PARTIAL")
    assert res["extracted_fields"].get("total_packages") is not None
