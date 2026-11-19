# Zero-Trust Report: WP-4G Packing List Color/Variant Breakdown

## A. Current State
- `packing_list_items` previously stored only single aggregate quantities (`qty_pkg`, `qty_pcs`) or unstructured carton ranges in `carton_numbers` JSON.
- Color breakdowns beneath an item line (such as the 11 color rows for the 12mm acoustic panels in Suzhou Yuheng Textile) were either collapsed or required manual workarounds.
- Extractor did not systematically attach child variants to the parent line item.

## B. Decision
- **Missing / Partially Covered**: Core `PackingListItem` table was present, but child variant relationship, validation engine, and extractor integration were missing.
- Implemented clean `packing_list_item_variants` table, pure sum validator `validate_variant_sums`, and extractor enhancements.

## C. Implementation
1. **Model**: `modules/import_documentation/packing_list_item_variants_model.py` (`PackingListItemVariant` with FK to `packing_list_items.packing_item_id`).
2. **Service**: `modules/import_documentation/packing_variants_service.py` (`validate_variant_sums` emitting `PL_VARIANT_SUM_MISMATCH` with severity `WARNING`).
3. **Extractor**: `modules/smart_document_upload/extractors/packing_list.py` (extracts color rows beneath lines and attaches to parent item).
4. **UI**: `frontend/lib/features/import_documentation/widgets/packing_variants_breakdown_widget.dart` (expandable variant breakdown table with live sum checking).
5. **Design Note**: `docs/design_notes/warehouse_receiving_by_variant.md` (Stage 9 receiving architecture).

## D. Tests Written and Run
- `tests/unit/test_packing_variants.py`:
  - `test_reference_shipment_11_colors_sum_pass`: 11 reference colors summing to 140 cartons / 1,400 pcs passes with zero findings.
  - `test_variant_sum_mismatch_warning`: 1 color modified to 15 cartons (145 total vs 140) correctly triggers `PL_VARIANT_SUM_MISMATCH` (WARNING).
  - `test_item_with_no_variants`: returns None.
  - `test_extractor_parses_color_rows`: validates extraction of color rows into structured variant dicts.
- Result: **4 passed in 1.04s** (100% green).

## E. Risks
- None: Schema change is strictly additive (new table, nullable relationship). Existing `packing_list_items` continue to function unchanged when no variants exist.
