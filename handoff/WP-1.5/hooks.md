# WP-1.5 Hooks & Shared File Handoff

## 1. CargoX Router (`modules/cargox/router.py`)
- **Status:** Verified.
- **Route:** `POST /api/v1/cargox/standard-invoice/parse` (`parse_supplier_invoice_excel`)
- **Note:** The endpoint is already defined as synchronous `def` with `file_bytes = file.file.read()`, offloading CPU-intensive `openpyxl` parsing to AnyIO worker threadpools. No further edits required by the Integrator.

## 2. Shared Hot Files
- No modifications were required in shared registries (`main.py`, `models`, `settings.py`, localization catalogs, etc.).
- Event loop unblocking across all 9 owned routers was achieved purely within the owned module routers:
  - `modules/customs_tariff/router.py`
  - `modules/transport_locations/router.py`
  - `modules/suppliers/router.py`
  - `modules/import_companies/router.py`
  - `modules/projects/router.py`
  - `modules/external_service_providers/router.py`
  - `modules/currencies/router.py`
  - `modules/financial_approval/router.py`
  - `modules/notifications/router.py`
