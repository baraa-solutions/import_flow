# WP-1C Hooks

## External Readers Replacement Table
The following read sites outside `modules/purchase_orders` should use `from modules.purchase_orders.display import display_description`:

1. **File**: `modules/cargox/cargox_document_service.py`
   - **Line**: 295 & 1100
   - **Current**: `"description": pi.main_description or pi.description_en or pi.description_ar or "Imported Item",`
   - **Replacement**: `"description": display_description(pi, lang="en") or "Imported Item",`

2. **File**: `modules/customs_consultation/service.py`
   - **Line**: 959
   - **Current**: `name=line.description_ar or line.description_en or line.item_code or "",`
   - **Replacement**: `name=display_description(line, lang="ar"),`

3. **File**: `modules/experience_guide/service.py`
   - **Line**: 327
   - **Current**: `"description": li.main_description or li.description_ar or "",`
   - **Replacement**: `"description": display_description(li, lang="ar"),`

4. **File**: `modules/file_closure/file_closure_workflow_service.py`
   - **Line**: 572
   - **Current**: `"description": itm.description_ar or itm.description_en or itm.main_description or "",`
   - **Replacement**: `"description": display_description(itm, lang="ar"),`

5. **File**: `modules/financial_settlement/actual_settlement_service.py`
   - **Line**: 1454
   - **Current**: `"item_name": pl.description_ar or pl.description_en or f"Item #{idx+1}",`
   - **Replacement**: `"item_name": display_description(pl, lang="ar") or f"Item #{idx+1}",`

6. **File**: `modules/import_documentation/draft_bl_service.py`
   - **Line**: 131
   - **Current**: `desc = itm.description_en or itm.description_ar or itm.item_code`
   - **Replacement**: `desc = display_description(itm, lang="en")`

7. **File**: `modules/split_shipments/service.py`
   - **Line**: 62
   - **Current**: `item_name=line.description_ar or line.description_en or line.main_description or "",`
   - **Replacement**: `item_name=display_description(line, lang="ar"),`
