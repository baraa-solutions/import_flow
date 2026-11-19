# WP-1C Report: PO Line Items — Optional Arabic Description

## A. Current State (Evidence)
- `modules/purchase_orders/model.py`: Line 106 defined `description_ar = Column(String(250), nullable=False)`.
- Active SQLite Database (`sorour_logistics.db`): `PRAGMA table_info(po_line_items)` confirmed column `description_ar` was `notnull=1`.
- `modules/purchase_orders/schemas.py`: Line 47 defined `description_ar: str = Field(..., min_length=2, max_length=250)`, rejecting line items without Arabic.
- `modules/purchase_orders/service.py`: Line 112 performed `description_ar=item.description_ar.strip()`, which caused an `AttributeError` when `description_ar` was `None`.
- `frontend/lib/features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart`: Line 67 had `labelText: 'الوصف بالعربية *'` and line 70 had validator `v == null || v.trim().isEmpty ? l.requiredField : null`.
- Readers across the repo: Multiple modules read `description_ar` (e.g. `cargox_document_service.py`, `experience_guide/service.py`, `file_closure_workflow_service.py`, `actual_settlement_service.py`, `draft_bl_service.py`), but lacked unified fallback resolution.

## B. Decision
- **Missing / Partially covered**. Implemented nullable `description_ar`, created unified `display_description(item, lang)` helper, removed mandatory UI validation, and fixed service `.strip()` calls.

## C. Implementation
1. **Model (`modules/purchase_orders/model.py`)**: Altered `description_ar` to `Column(String(250), nullable=True)`.
2. **Schemas (`modules/purchase_orders/schemas.py`)**: Changed `description_ar` to `Optional[str] = Field(None, max_length=250)` in `POLineItemBase` and `Optional[str] = None` in `POLineItemBalanceItem`.
3. **Display Precedence (`modules/purchase_orders/display.py`)**: Created `display_description(item, lang="ar")` returning the localized description with fallback to the alternative language, main_description, or item_code.
4. **Service (`modules/purchase_orders/service.py`)**: Replaced `item.description_ar.strip()` with `_strip(item.description_ar)` to prevent `NoneType` attribute errors.
5. **Frontend**:
   - `purchase_order_model.dart`: Changed constructor to `this.descriptionAr = ''`.
   - `po_line_item_identification_section.dart`: Removed asterisk and removed mandatory validator.

## D. Tests Written & Run
- `tests/unit/test_po_optional_desc_ar.py`: 7/7 tests passed (100% green).
- Tested: English-only creation in schema and ORM model, display fallback in Arabic and English, Arabic-only fallback, both present, fallback to main description and code, and serialization export safety with `None`.

## E. Risks
- In SQLite, changing `description_ar` to nullable requires Alembic batch alteration (`batch_alter_table`). The specification is provided in `schema.md` for the Integrator.
