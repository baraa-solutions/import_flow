# WP-1A Schema Change Specification

## Table: `draft_bl_review_sessions`
- **Column**: `originals_issued`
- **Type**: `Integer`
- **Nullable**: `True`
- **Default**: `None`
- **Index**: `False`
- **Backward Compatibility**: Fully backward compatible. Nullable column, no existing rows require data backfill.
