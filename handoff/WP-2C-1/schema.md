# Database Schema Changes — WP-2C-1 (Certificate of Origin Retrospective & Completeness)

## Table: `coo_review_sessions`

All new columns are backward-compatible, nullable, and have no foreign key dependencies.

| Column Name | Type | Nullable | Default | Index | Description |
|---|---|---|---|---|---|
| `serial_number` | `VARCHAR(100)` | `YES` | `NULL` | `NO` | Official serial / tracking code on COO (e.g., CCPIT3142600038374). |
| `is_issued_retrospectively` | `BOOLEAN` | `YES` | `FALSE` | `NO` | Flag indicating whether certificate was issued after shipment/sailing date. |
| `exporter_declaration_place` | `VARCHAR(100)` | `YES` | `NULL` | `NO` | Box 11: City where exporter declaration was signed. |
| `exporter_declaration_date` | `DATE` | `YES` | `NULL` | `NO` | Box 11: Date of exporter declaration. |
| `certifying_authority_place` | `VARCHAR(100)` | `YES` | `NULL` | `NO` | Box 12: City where certifying authority stamped/certified. |
| `certification_date` | `DATE` | `YES` | `NULL` | `NO` | Box 12: Date of certification by chamber / authority. |
| `hs_code` | `VARCHAR(50)` | `YES` | `NULL` | `NO` | HS code or 4-digit heading (e.g., 5602) recorded on certificate. |
| `gross_weight_kg` | `FLOAT` | `YES` | `NULL` | `NO` | Total gross weight in kilograms. |
| `packages_count` | `INTEGER` | `YES` | `NULL` | `NO` | Total package / carton count. |
| `acid_number` | `VARCHAR(50)` | `YES` | `NULL` | `NO` | 19-digit Egyptian ACID number recorded in remarks. |

## Raw SQL Migration Snippet

```sql
ALTER TABLE coo_review_sessions ADD COLUMN serial_number VARCHAR(100) NULL;
ALTER TABLE coo_review_sessions ADD COLUMN is_issued_retrospectively BOOLEAN DEFAULT 0;
ALTER TABLE coo_review_sessions ADD COLUMN exporter_declaration_place VARCHAR(100) NULL;
ALTER TABLE coo_review_sessions ADD COLUMN exporter_declaration_date DATE NULL;
ALTER TABLE coo_review_sessions ADD COLUMN certifying_authority_place VARCHAR(100) NULL;
ALTER TABLE coo_review_sessions ADD COLUMN certification_date DATE NULL;
ALTER TABLE coo_review_sessions ADD COLUMN hs_code VARCHAR(50) NULL;
ALTER TABLE coo_review_sessions ADD COLUMN gross_weight_kg FLOAT NULL;
ALTER TABLE coo_review_sessions ADD COLUMN packages_count INTEGER NULL;
ALTER TABLE coo_review_sessions ADD COLUMN acid_number VARCHAR(50) NULL;
```
