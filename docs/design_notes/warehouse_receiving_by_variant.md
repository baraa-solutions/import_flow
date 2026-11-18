# Design Note: Warehouse Receiving by Variant

## Architectural Context
In import shipments of fabrics, acoustic panels, furniture, and garments (e.g. Suzhou Yuheng Textile), a single customs declaration line / purchase order line represents a homogeneous commodity (e.g. HS 5602 PET Acoustic Panels 12mm), but the physical delivery arrives categorized across multiple color codes and carton variants (e.g. YH-808, YH-658, YH-815).

## Data Model Foundation
The `packing_list_item_variants` table provides the atomic relationship:
- `item_id`: Foreign key to `packing_list_items.packing_item_id`.
- `variant_code`: Granular SKU / color code identifier.
- `cartons`: Declared package count for this variant.
- `pcs`: Declared piece count for this variant.

## Future Warehouse Receiving Workflow (Stage 9 / WR Module)
1. **Barcode / QR Scanning**:
   - Each carton carries a shipping mark / color label (e.g., `YH-808 [10/100]`).
   - Receiving clerks scan the variant code on arrival at the warehouse staging area.
2. **Real-time Reconciliation**:
   - The system tallies actual scanned cartons against `packing_list_item_variants.cartons`.
   - Discrepancy flags (e.g. `WR_VARIANT_OVER_RECEIVED`, `WR_VARIANT_SHORT_RECEIVED`) warn the receiving supervisor before final gate-in signoff.
3. **Location Bin Packing**:
   - Variants can be directed to designated warehouse rack locations or zones according to project/sales allocation without splitting the primary purchase order line.
