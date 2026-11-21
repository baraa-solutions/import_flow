# WP-1.7 Schema Changes

## Summary
No database schema migrations or Alembic revisions are required for Work Package 1.7.

## Rationale
Estimated freight accrual (`EST-FRT-ACCRUAL`) is an operational ledger accrual line dynamically assembled during invoice aggregation (`aggregate_shipment_invoices_service`). It sources figures directly from existing tables:
- `freight_rfq_requests`
- `freight_quotation_items`
- `shipment_bookings`

No database tables or columns were added, renamed, or modified.
