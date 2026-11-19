# WP-1C Schema Change Specification

## Table: `po_line_items`
- **Column**: `description_ar`
- **Existing State**: `VARCHAR(250)`, `nullable=False`
- **Target State**: `VARCHAR(250)`, `nullable=True`
- **Default**: `None`
- **Index**: `False`
- **SQLite Migration Strategy**:
  In SQLite, altering a column's nullability constraint requires `batch_alter_table`:
  ```python
  with op.batch_alter_table("po_line_items", schema=None) as batch_op:
      batch_op.alter_column(
          "description_ar",
          existing_type=sa.String(length=250),
          nullable=True,
      )
  ```
- **Backward Compatibility**: Fully backward compatible. All existing rows retain their values; new rows may omit Arabic description.
