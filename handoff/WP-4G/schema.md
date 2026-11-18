# Schema Changes: WP-4G Packing List Item Variants

## Table: packing_list_item_variants
Creates new table `packing_list_item_variants` to support granular SKU/color/size distribution beneath `packing_list_items`.

```sql
CREATE TABLE packing_list_item_variants (
    variant_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    variant_code VARCHAR(100) NOT NULL,
    cartons NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    pcs NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    gross_weight_kg NUMERIC(12, 4) NULL,
    net_weight_kg NUMERIC(12, 4) NULL,
    cbm NUMERIC(10, 4) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_packing_list_item_variants_item_id
        FOREIGN KEY (item_id) REFERENCES packing_list_items (packing_item_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_packing_list_item_variants_item_id ON packing_list_item_variants (item_id);
CREATE INDEX ix_packing_list_item_variants_variant_code ON packing_list_item_variants (variant_code);
```

### Model Reference
- File: `modules/import_documentation/packing_list_item_variants_model.py`
- Class: `PackingListItemVariant`
- Relationship: Added to `PackingListItem` as `variants`. Backward compatible (new table, nullable optional relation).
