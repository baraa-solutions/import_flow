# WP-A2: Schema / Validation Regressions — Purchase Order Line Item Description

## A. Current State with File:Line Evidence

1. **Pydantic Schema Definition (`modules/purchase_orders/schemas.py`):**
   - At line 47:
     ```python
     class POLineItemBase(BaseModel):
         item_code: Optional[str] = Field(None, max_length=50)
         main_description: Optional[str] = Field(None, max_length=250, description="الوصف الرئيسي للصنف / Main Description")
         description_ar: Optional[str] = Field(None, min_length=2, max_length=250, description="الوصف بالعربية (اختياري)")
         description_en: Optional[str] = Field(None, max_length=250, description="الوصف بالإنجليزية")
     ```
   - `POLineItemCreate` (`modules/purchase_orders/schemas.py:59`) inherits from `POLineItemBase` without overriding `description_ar`.
   - `POLineItemResponse` (`modules/purchase_orders/schemas.py:64`) inherits from `(POLineItemBase, LegacyRowTolerantModel)` with `@read_model`, permitting deserialization of legacy DB rows with invalid lengths without throwing `ResponseValidationError`.

2. **Database Column Lengths Comparison (`master_items` vs `po_line`):**
   - **`po_line_items.description_ar`**:
     - SQLAlchemy Model (`modules/purchase_orders/model.py:106`): `description_ar = Column(String(250), nullable=True)  # Optional per WP-1C`
     - Alembic Migration (`alembic/versions/7a8b9c0d1e2f_batch1_originals_exw_desc_ar.py:39`): `existing_type=sa.String(length=250), nullable=True`
     - Column length: **250 characters**.
   - **`master_items.description_ar`**:
     - SQLAlchemy Model (`modules/master_items/model.py:36`): `description_ar = Column(String(500), nullable=False, index=True)`
     - Alembic Migration (`alembic/versions/e1a2b3c4d5e6_create_master_items_and_catalogs_tables.py:33`): `sa.Column('description_ar', sa.String(length=500), nullable=False)`
     - Column length: **500 characters**.
   - **Contract Integrity**:
     - `master_items` (500) represents the central catalog master SKU specification repository.
     - `po_line_items` (250) represents procurement order line item snapshots.
     - Neither column is shrunk. `POLineItemBase.description_ar` `max_length` strictly matches `po_line_items` (250).

3. **Historical Regression Context:**
   - Commit `9f833329` (WP-1C) made `description_ar` optional but accidentally removed `min_length=2`:
     `description_ar: Optional[str] = Field(None, max_length=250, description="الوصف بالعربية (اختياري)")`
   - Commit `08a5b988` (`fix(wave1-followups)`) restored `min_length=2`:
     `description_ar: Optional[str] = Field(None, min_length=2, max_length=250, description="الوصف بالعربية (اختياري)")`
   - However, a dedicated test suite verifying both schema and route validation with negative test cases and DB column length contracts was missing.

---

## B. Decision (Confirmed/Partial/Not an issue)

- **Decision:** **Not an issue (Confirmed Resolved & Hardened with Test Suite)**.
- The schema definition in `modules/purchase_orders/schemas.py:47` is confirmed fully compliant:
  1. `None` is explicitly accepted as default and allowed value.
  2. Any valid Arabic string with $\ge 2$ characters and $\le 250$ characters is accepted.
  3. Single-character strings (`"A"`, `"ب"`, etc.) and empty strings (`""`) are rejected with `ValidationError` and HTTP 422 `Unprocessable Entity`.
  4. Strings exceeding 250 characters are rejected with `ValidationError` and HTTP 422 `Unprocessable Entity`.
  5. Legacy database records with 1-character descriptions are tolerated on read/list endpoints via `LegacyRowTolerantModel`.

---

## C. Minimal Implementation

1. **Schema (`modules/purchase_orders/schemas.py:47`):**
   ```python
   description_ar: Optional[str] = Field(
       None,
       min_length=2,
       max_length=250,
       description="الوصف بالعربية (اختياري)",
   )
   ```
2. **Dedicated Test Suite (`tests/unit/test_purchase_orders_schema.py`):**
   - Created a comprehensive test file covering schema-level validation, response model legacy tolerance, database column length contracts, and FastAPI route-level HTTP status code verification.

---

## D. Tests Including Negative Tests

Executed command:
```bash
python -m pytest tests/unit/test_purchase_orders_schema.py -v
```
**Results:** **15 passed in 10.97s** (100% pass rate).

### Test Coverage Details:

| # | Test Function | Type | Scope | Description / Expected Behavior |
|---|---|---|---|---|
| 1 | `test_po_line_item_schema_accepts_none` | Positive | Schema | `description_ar=None` is accepted by `POLineItemBase` and `POLineItemCreate`. |
| 2 | `test_po_line_item_schema_accepts_valid_arabic_string` | Positive | Schema | Valid Arabic string (`"شاحن لاسلكي 15 واط معتمد"`) is accepted. |
| 3 | `test_po_line_item_schema_accepts_boundary_length_250` | Positive | Boundary | String of exactly 250 characters is accepted without truncation. |
| 4 | `test_po_line_item_schema_rejects_single_latin_character` | **Negative** | Schema | Single char `"A"` raises `ValidationError` (`string_too_short`). |
| 5 | `test_po_line_item_schema_rejects_single_arabic_character` | **Negative** | Schema | Single Arabic char `"ب"` raises `ValidationError` (`string_too_short`). |
| 6 | `test_po_line_item_schema_rejects_empty_string` | **Negative** | Schema | Empty string `""` raises `ValidationError` (`string_too_short`). |
| 7 | `test_po_line_item_schema_rejects_exceeding_max_length_251` | **Negative** | Schema | String of 251 characters raises `ValidationError` (`string_too_long`). |
| 8 | `test_po_line_item_response_tolerates_legacy_invalid_data` | Positive | Response | `POLineItemResponse` deserializes legacy rows with `description_ar="A"`. |
| 9 | `test_db_column_lengths_master_items_vs_po_line` | Contract | Database | Asserts `POLineItem` length is 250, `MasterItem` length is 500, schema matches 250. |
| 10 | `test_route_create_po_with_none_description_ar` | Positive | Route | `POST /api/v1/purchase-orders` with `description_ar=None` returns **201 Created**. |
| 11 | `test_route_create_po_with_valid_arabic_description_ar` | Positive | Route | `POST /api/v1/purchase-orders` with valid Arabic returns **201 Created**. |
| 12 | `test_route_create_po_rejects_single_char_latin_with_422` | **Negative** | Route | `POST /api/v1/purchase-orders` with `"A"` returns **HTTP 422 Unprocessable Entity**. |
| 13 | `test_route_create_po_rejects_single_char_arabic_with_422` | **Negative** | Route | `POST /api/v1/purchase-orders` with `"ب"` returns **HTTP 422 Unprocessable Entity**. |
| 14 | `test_route_create_po_rejects_exceeding_max_length_with_422` | **Negative** | Route | `POST /api/v1/purchase-orders` with 251 chars returns **HTTP 422 Unprocessable Entity**. |
| 15 | `test_route_update_po_validates_description_ar` | Positive & Negative | Route | `PUT /api/v1/purchase-orders/{id}` with `"A"` returns **422**, valid Arabic returns **200**. |

Additionally, existing related test suites were executed to verify zero regression:
- `tests/unit/test_po_optional_desc_ar.py`: **7 passed**
- `tests/unit/test_be01_legacy_responses.py`: **3 passed**

---

## E. Risks

1. **Zero Database Drift / Data Loss:**
   - Active database `sorour_logistics.db` was not touched.
   - Column types remain unaltered: `po_line_items.description_ar` is `VARCHAR(250)` and `master_items.description_ar` is `VARCHAR(500)`. Neither column was shrunk.
2. **Client Validation Errors:**
   - Clients that previously sent single-character placeholders (e.g. `"-"` or `"A"`) will receive HTTP 422 errors. Frontend must send `null`/`None` or omit the field when an Arabic description is not specified.
3. **Legacy Data Resiliency:**
   - Legacy rows stored prior to WP-1C with 1-character values are safely parsed and returned by the API via `LegacyRowTolerantModel` on all read endpoints without raising 500 errors.
