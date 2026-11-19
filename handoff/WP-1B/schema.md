# WP-1B Schema Change Specification

## Table: `original_documents_collection_sessions`
- **Existing Column Used**: `documents_list` (JSON)
- **JSON Field Additions** (inside document item objects):
  - `originals_issued`: Optional integer, total number of original B/Ls issued.
  - `originals_received_count`: Optional integer, count of original B/L copies received.
  - `original_copies`: List of objects `[{"copy_number": 1, "courier_awb": "...", "sent_date": "...", "received_date": "...", "received_by": "...", "is_received": true}]`.
  - `is_electronic`: Boolean, default false.
  - `electronic_platform`: Optional string (e.g. "CargoX").
- **Backward Compatibility**: Fully backward compatible. No table or column alterations required; stored within existing JSON schema.
