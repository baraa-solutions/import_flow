# Zero-Trust Report: WP-4C COO Shipping Marks (N/M)

## A. Current State
- `CertificateOfOriginReviewSession` previously had no dedicated column for Box 6 (`marks_and_numbers`).
- `ai_certificate_parser.py` did not extract Box 6 marks and numbers separately from product description.
- No comparison existed between COO marks and B/L marks.

## B. Decision
- **Missing**: Fully missing. Implemented column, parser extraction, normalizer for N/M conventions, comparison rule, and UI widget.

## C. Implementation
1. **Model & Schema**:
   - Added `marks_and_numbers` (String 200, nullable) to `CertificateOfOriginReviewSession` in `modules/import_documentation/model.py`.
   - Updated schemas in `modules/import_documentation/schemas.py`.
2. **Parser**:
   - `modules/import_documentation/ai_certificate_parser.py`: added extraction of Box 6 marks and numbers.
3. **Validation & Normalization**:
   - `modules/import_documentation/certificate_review_service.py`: implemented `normalize_shipping_marks` (collapses "N/M", "NM", "NO MARKS", etc. to None).
   - Implemented `check_coo_bl_marks`: compares marks ONLY when both are real marks. If either is N/M, returns None (pass). If both are real marks and differ, returns `COO_BL_MARKS_MISMATCH` with severity `WARNING`.
   - Integrated into the 4-tab comparison matrix engine.
4. **UI**:
   - `frontend/lib/features/import_documentation/widgets/coo_marks_field.dart`: bilingual editable field for Box 6 marks.

## D. Tests Written and Run
- `tests/unit/test_coo_shipping_marks.py`:
  - `test_nm_on_both_passes`: N/M on both sides produces no finding.
  - `test_one_side_nm_one_side_real_passes`: One side N/M and other side real marks produces no finding.
  - `test_real_marks_equal_passes`: Identical real marks pass.
  - `test_real_marks_differ_warning`: Different real marks trigger `COO_BL_MARKS_MISMATCH` (WARNING).
  - `test_reference_shipment_coo_marks_nm`: Reference shipment (CCPIT COO marks N/M) passes cleanly.
  - `test_normalizer_variations`: Validates multiple N/M syntax variants.
- Result: **6 passed in 1.14s** (100% green).

## E. Risks
- None: Fully nullable and backward compatible. Does not block clearance when marks are N/M.
