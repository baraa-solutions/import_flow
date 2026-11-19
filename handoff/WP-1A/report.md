# WP-1A Report: Draft B/L Review — Number of Original B/Ls

## A. Current State (Evidence)
- `modules/import_documentation/model.py`: `DraftBLReviewSession` (lines 330-365) had columns for `packages_count`, `net_weight_kg`, `measurement_cbm`, but lacked `originals_issued`.
- `modules/import_documentation/ai_bl_parser.py`: The OCR cleaner stripped "ORIGINAL" as boilerplate; neither `_heuristic_multi_carrier_extractor` nor `extract_draft_bl_with_ai` parsed the count of original bills of lading issued.
- `modules/import_documentation/draft_bl_service.py`: Service did not accept or synchronize original B/L counts into review sessions.
- `frontend/lib/features/import_documentation/models/import_documentation_model.dart` and `draft_bl_freight_terms_card.dart`: No field or UI component showed the issued originals count.

## B. Decision
- **Missing**. Implemented extraction, model persistence, schemas, and UI display.

## C. Implementation
1. **Model (`modules/import_documentation/model.py`)**: Added `originals_issued: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)` to `DraftBLReviewSession`.
2. **Parser (`modules/import_documentation/ai_bl_parser.py`)**: Added `extract_number_of_originals(raw_text)` handling:
   - "THREE", "TWO", "ONE", "FOUR", "FIVE", "SIX" -> 1..6
   - Arabic words ("ثلاثة", "اثنان", "واحد") and numerals ("٣", "٢", "١") -> 1..6
   - Fraction notations ("3/3", "2/2", "1/1") -> 3, 2, 1
   - Parenthetical formats ("THREE (3)", "3 (THREE)") -> 3
   - Contextual mentions ("3 original B/Ls") -> 3
   - Graceful fallback to `None` on missing, zero, or garbage input.
   - Integrated into `_heuristic_multi_carrier_extractor` and exported in `__all__`.
3. **Schemas (`modules/import_documentation/schemas.py`)**: Added `originals_issued: Optional[int] = None` to `DraftBLReviewBase` and `DraftBLReviewUpdate`.
4. **Service (`modules/import_documentation/draft_bl_service.py`)**: Synchronized `originals_issued` across version branching and session updates.
5. **Frontend**:
   - `DraftBLReviewModel` in `import_documentation_model.dart` updated with `originalsIssued` (null-safe, optional).
   - `DraftBlFreightTermsCard` and `DraftBlReviewSheetView` updated to display "Originals Issued" / "أصول البوليصة".

## D. Tests Written & Run
- `tests/unit/test_draft_bl_originals.py`: 10/10 tests passed (100% green).
- Tested: "THREE", "3", "3/3", "THREE (3)", Arabic words/numerals, missing value, garbage text, reference shipment (NBCY2609067 -> 3 originals), model nullable initialization, and schema serialization.

## E. Risks
- Zero migration risk: `originals_issued` is strictly nullable with `default=None`.
