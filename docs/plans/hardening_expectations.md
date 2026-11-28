# Hardening Expectations Specification — Expiry & Matching Rules

- **Branch:** `fix/expiry-and-matching-hardening` (created from `main` @ `3bd829823b8ee4da5c30822e76ba207c0637dbbe`)
- **Rule:** Immutable after Commit 1. Do NOT modify this file in later commits.
- **Scope Exclusions (Untouched):** B3, B4, B5, C1–C5, Smart Nafeza, schema of `company_goeic_registrations`.

---

## Step 0.2 Inventory: Code Locations & Current Constants

### 1. Places Reading Decree 43 / White List / Expiry
1. `modules/compliance/service.py:176-373` (`pre_acid_compliance_check`)
   - **Owner model queried:** `ImportCompany` (via `request.company_id`, currently only to check existence/lookup indirectly and via `CompanyGoeicRegistration.company_id`).
   - **Current gap:** Reads `CompanyGoeicRegistration` (`status in ("ACTIVE", "GRACE_PERIOD")` for `DECREE_43`; `status == "ACTIVE"` for `WHITE_LIST_770`). Ignores `import_companies` expiry/flag columns and ignores `suppliers`.
2. `modules/integrations/goeic_client.py:80-171` (`GOEICIntegrationClient.check_compliance`)
   - **Owner model queried:** `Supplier` (via `request.supplier_id`).
   - **Current gap:** Reads `supplier.registered_decree_43`, `supplier.white_list_registered`, and `GOEIC-` prefix on `foreign_exporter_id`; ignores `decree_43_expiry` and `white_list_expiry`.
3. `modules/vendor_quality/inspection_gate.py:172-335` (`evaluate_inspection_gate`)
   - **Owner model queried:** `Supplier` (resolved via `vendor_id` or `ImportFile.supplier_id` or `PurchaseOrder.vendor_id`).
   - **Current gap:** Reads `supplier.registered_decree_43` and `supplier.white_list_registered` (L279-280); ignores `decree_43_expiry` and `white_list_expiry`.
4. `modules/goeic/service.py:131-287` (`compute_registration_status`)
   - **Owner model queried:** `ImportCompany` (`company_id`) + `company_certifications`.
   - **Current gap:** Display-only (`_format_registration_response`); evaluates `iso_9001_expiry`, `wipo_expiry`, `euipo_expiry`, `brand_expiry`, `iso_expiry` rather than `decree_43_expiry` / `white_list_expiry`.

### 2. Current `GRACE` Values & Source
- `modules/goeic/service.py:228-235` (`DECREE_43`): hardcoded `0 <= days_remaining <= 30 -> GRACE_PERIOD` **before** expiry, and `< 0 -> SUSPENDED_EXPIRED`.
- `modules/goeic/service.py:265-272` (`WHITE_LIST_770`): hardcoded `0 <= days_remaining <= 60 -> GRACE_PERIOD` **before** expiry.
- **Required owner fix:** Move thresholds to `settings.py` (`EXPIRY_WARNING_DAYS = 30`, `DECREE43_GRACE_DAYS = 30`). Decree 43 has `EXPIRING_SOON` (`0..30` days before expiry) and `GRACE` (`1..30` days **after** expiry); White List has NO grace period (expired `< 0` days -> `EXPIRED` immediately).

### 3. Matching & Validation Locations
- **B1:** `modules/compliance/service.py:72-130` (`_match_origin_and_factory`) — currently matches Country OR Factory with substring (`in`) checks.
- **A3:** `modules/compliance/service.py:133-145` (`_match_hs_code`) and `modules/import_documentation/ai_reconciliation_matcher.py:931-966` (`CHK_HS_CODE` truncates to `[:6]`).
- **A4 & A5:** `modules/smart_document_upload/cross_checker.py:233-282` (`round(..., 2)` + `3.0%` tolerance) and `modules/import_documentation/ai_reconciliation_matcher.py:856-901` (`_numeric_tolerance_match` `1.0%`/`1.5%` + `round`) & `L1016-1057` (`CHK_ARITHMETIC` missing line-item weights check).
- **A7:** `modules/smart_document_upload/cross_checker.py:413-432` (`date_ok = True` hardcoded) and `modules/common/doc_sequence.py:19-76` (`parse_flexible_date`).

### 4. Null-Clearing Date Bug Locations
- `frontend/lib/features/suppliers/models/supplier_model.dart:251-258` (`if (xExpiry != null)` omits cleared dates).
- `frontend/lib/features/import_companies/models/import_company_model.dart:150-159, 172-177` (`if (xExpiry != null)` in `toJson()` and `toLegacyJson()`).

---

## Stage A: Expiry & Validity Rules (`1.1` – `1.5`)

### `1.1` & `1.2` Shared Validity Helper (`modules/common/registration_validity.py`)
Configuration in `settings.py`:
- `EXPIRY_WARNING_DAYS = 30` (env-configurable)
- `DECREE43_GRACE_DAYS = 30` (env-configurable)

Reference date used in test vectors below: `ref = date(2026, 11, 24)`.

| ID | Input (`registered`, `expiry_date`, `ref`, `type`) | Expected Status | Valid/Active? | Expected Alert Code & Level |
|---|---|---|---|---|
| RV-01 | `(False, None, ref, DECREE_43)` | `NOT_REGISTERED` | `False` | `None` (caller handles unregistered) |
| RV-02 | `(False, ref+90d, ref, DECREE_43)` | `NOT_REGISTERED` | `False` | `None` |
| RV-03 | `(True, None, ref, DECREE_43)` | `NO_EXPIRY_DATE` | `True` (non-blocking) | `REGISTRATION_EXPIRY_MISSING` (`WARNING`) |
| RV-04 | `(True, None, ref, WHITE_LIST_770)` | `NO_EXPIRY_DATE` | `True` (non-blocking) | `REGISTRATION_EXPIRY_MISSING` (`WARNING`) |
| RV-05 | `(True, ref+31d, ref, DECREE_43)` | `VALID` | `True` | `None` |
| RV-06 | `(True, ref+30d, ref, DECREE_43)` | `EXPIRING_SOON` | `True` | `REGISTRATION_EXPIRING_SOON` (`INFO`) |
| RV-07 | `(True, ref+0d, ref, DECREE_43)` | `EXPIRING_SOON` | `True` | `REGISTRATION_EXPIRING_SOON` (`INFO`) |
| RV-08 | `(True, ref-1d, ref, DECREE_43)` | `GRACE` | `True` | `REGISTRATION_IN_GRACE` (`WARNING`) |
| RV-09 | `(True, ref-30d, ref, DECREE_43)` | `GRACE` | `True` | `REGISTRATION_IN_GRACE` (`WARNING`) |
| RV-10 | `(True, ref-31d, ref, DECREE_43)` | `EXPIRED` | `False` | `REGISTRATION_EXPIRED` |
| RV-11 | `(True, ref+30d, ref, WHITE_LIST_770)` | `EXPIRING_SOON` | `True` | `REGISTRATION_EXPIRING_SOON` (`INFO`) |
| RV-12 | `(True, ref-1d, ref, WHITE_LIST_770)` | `EXPIRED` (0 grace!) | `False` | `REGISTRATION_EXPIRED` |
| RV-13 | `(True, ref+45d, ref, WHITE_LIST_770)` | `VALID` (not 60-day grace!) | `True` | `None` |
| RV-14 | Settings override (`EXPIRY_WARNING_DAYS=15`, `ref+20d`, `DECREE_43`) | `VALID` | `True` | `None` |
| RV-15 | Settings override (`DECREE43_GRACE_DAYS=10`, `ref-15d`, `DECREE_43`) | `EXPIRED` | `False` | `REGISTRATION_EXPIRED` |

---

### `1.3` & `1.4` Four Compliance Engines Expectations Matrix
Each engine preserves its existing owner model and evaluates the 5 states `(VALID, EXPIRING_SOON, GRACE, NO_EXPIRY_DATE, EXPIRED)` + `NOT_REGISTERED` for both `DECREE_43` and `WHITE_LIST_770`:

#### Engine 1: `pre_acid_compliance_check` (Owner: `ImportCompany`)
Reads `ImportCompany` (`registered_decree_43`, `decree_43_expiry`, `white_list_registered`, `white_list_expiry`) alongside `CompanyGoeicRegistration`, emitting `REGISTRATION_SOURCE_CONFLICT` on source conflict:
- **Decree 43 `VALID` (with matching factory/origin/HS when list exists, or active `ImportCompany` registration):** `can_issue_acid=True`, `decree_43_covered=True`, `overall_status="COMPLIANT"`.
- **Decree 43 `EXPIRING_SOON`:** `can_issue_acid=True`, `decree_43_covered=True`, alert `INFO` `REGISTRATION_EXPIRING_SOON`.
- **Decree 43 `GRACE`:** `can_issue_acid=True`, `decree_43_covered=True`, `overall_status="WARNING"`, alert `WARNING` `REGISTRATION_IN_GRACE`.
- **Decree 43 `NO_EXPIRY_DATE`:** `can_issue_acid=True`, `decree_43_covered=True`, `overall_status="WARNING"`, alert `WARNING` `REGISTRATION_EXPIRY_MISSING`.
- **Decree 43 `EXPIRED`:** `can_issue_acid=False`, `decree_43_covered=False`, `overall_status="BLOCKED"`, alert `ERROR` `REGISTRATION_EXPIRED`.
- **White List `VALID`:** `white_list_benefited=True`, alert `INFO` `WHITE_LIST_ACTIVE`.
- **White List `EXPIRING_SOON`:** `white_list_benefited=True`, alerts `WHITE_LIST_ACTIVE` + `INFO` `REGISTRATION_EXPIRING_SOON`.
- **White List `NO_EXPIRY_DATE`:** `white_list_benefited=True`, alerts `WHITE_LIST_ACTIVE` + `WARNING` `REGISTRATION_EXPIRY_MISSING`.
- **White List `EXPIRED` (even `-1d`, no grace!):** `white_list_benefited=False`, alert `REGISTRATION_EXPIRED`.
- **Phase 0 Case A Replay:** `ImportCompany(registered_decree_43=True, decree_43_expiry=2020-01-01, white_list_registered=True, white_list_expiry=2020-01-01)` EVEN WITH `CompanyGoeicRegistration(status="ACTIVE")`: `overall_status="BLOCKED"`, `can_issue_acid=False`, `decree_43_covered=False`, `white_list_benefited=False`, alerts contain `REGISTRATION_EXPIRED` and `REGISTRATION_SOURCE_CONFLICT`.

#### Engine 2: `GOEICIntegrationClient.check_compliance` (Owner: `Supplier`)
Reads `Supplier` (`registered_decree_43`, `decree_43_expiry`, `white_list_registered`, `white_list_expiry`):
- **Decree 43 `VALID` / `EXPIRING_SOON` / `GRACE` / `NO_EXPIRY_DATE`:** `is_factory_registered=True`; appropriate alert code (`None` / `REGISTRATION_EXPIRING_SOON` (`INFO`) / `REGISTRATION_IN_GRACE` (`WARNING`) / `REGISTRATION_EXPIRY_MISSING` (`WARNING`)).
- **Decree 43 `EXPIRED` / `NOT_REGISTERED` (even if `foreign_exporter_id` starts with `"GOEIC-"` when expired):** `is_factory_registered=False`, when Decree 43 mandated -> `overall_compliance_verdict="BLOCKED_DECREE_43_VIOLATION"`, alert `ERROR` `REGISTRATION_EXPIRED` (when expired).
- **White List `EXPIRED` (`-1d`):** `requires_preshipment_inspection=True` (no exemption), alert `REGISTRATION_EXPIRED`.

#### Engine 3: `evaluate_inspection_gate` (Owner: `Supplier`)
Reads `Supplier` (`registered_decree_43`, `decree_43_expiry`, `white_list_registered`, `white_list_expiry`):
- **White List `VALID` / `EXPIRING_SOON` / `NO_EXPIRY_DATE` (with Decree 43 valid):** `is_white_list=True`, `decision="EXEMPT_WHITE_LIST"`, plus alert (`REGISTRATION_EXPIRING_SOON` / `REGISTRATION_EXPIRY_MISSING`).
- **White List `EXPIRED` (`-1d`) + Decree 43 `EXPIRED` / `VALID`:** `is_white_list=False`, NO `EXEMPT_WHITE_LIST`, alert `REGISTRATION_EXPIRED`.
- **Decree 43 `GRACE` (no valid White List):** `is_decree_43=True`, alert `REGISTRATION_IN_GRACE`.
- **Phase 0 Case E Replay:** `Supplier(registered_decree_43=True, decree_43_expiry=2020-01-01, white_list_registered=True, white_list_expiry=2020-01-01)` -> `decision != "EXEMPT_WHITE_LIST"` (`MANDATORY_PSI`), `is_decree_43=False`, `is_white_list=False`, alerts contain `REGISTRATION_EXPIRED`.

#### Engine 4: `compute_registration_status` (Owner: `ImportCompany`)
Reads `ImportCompany` (`registered_decree_43`, `decree_43_expiry`, `white_list_registered`, `white_list_expiry`) via `evaluate_registration_validity`:
- `VALID` / `EXPIRING_SOON` / `NO_EXPIRY_DATE` -> `computed_status=ACTIVE` (with `validity_state` & `alert_code` metadata).
- `GRACE` (`-1..-30d` for `DECREE_43`) -> `computed_status=GRACE_PERIOD`, `alert_code=REGISTRATION_IN_GRACE`.
- `EXPIRED` (`<-30d` for `DECREE_43`, `<0d` for `WHITE_LIST_770`) -> `computed_status=SUSPENDED_EXPIRED`, `alert_code=REGISTRATION_EXPIRED`.
- `NOT_REGISTERED` -> `computed_status=NOT_REQUIRED`.

---

### `1.5` Null-Clearing Date Bug (`suppliers` & `import_companies`)
- **Dart `SupplierModel.toJson()`:** When `decree43Expiry == null` / `whiteListExpiry == null` (or other compliance dates), JSON map MUST include `'decree_43_expiry': null`, `'white_list_expiry': null` so explicit clearing in edit dialog persists on `PUT`.
- **Dart `ImportCompanyModel.toJson()` & `toLegacyJson()`:** Same fix — include `'decree_43_expiry': null`, `'white_list_expiry': null`, `'iso_expiry': null` when null.
- **Backend API (`PUT /api/v1/suppliers/{id}` and `PUT /api/v1/import-companies/{id}`):**
  - Sending `{"decree_43_expiry": null, "white_list_expiry": null}` clears DB dates to `NULL`.
  - Omitting `"decree_43_expiry"` from JSON body preserves existing DB date.

---

## Stage 2: Matching Hardening Rules (`B1`, `A3`, `A4`, `A5`, `A7`)

### `B1` Origin & Factory Pair Matching (`_match_origin_and_factory`)
Normalization: `lower()`, remove legal forms (`gmbh`, `spa`, `s.p.a`, `sas`, `s.a.s`, `co`, `kg`, `ltd`, `inc`, `s.a.`, `sa`), remove punctuation, collapse whitespace; normalize country aliases (`CN` <-> `china`, `DE` <-> `germany`, etc.) with exact equality (zero substring/fuzzy matching).

| ID | Approved List | Request `(country, manufacturer)` | Expected Match & Outcome |
|---|---|---|---|
| B1-01 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Germany', 'Steelcase KG')` | Match (`True`, `COMPLIANT`) |
| B1-02 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Germany', 'Other Factory Ltd')` | Mismatch (`False`, `BLOCKED` `ORIGIN_MISMATCH`) |
| B1-03 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Spain', 'Steelcase KG')` | Mismatch (`False`, `BLOCKED` `ORIGIN_MISMATCH`) |
| B1-04 | `[{'factory': 'Steelcase GmbH', 'country': 'Germany'}]` | `('Germany', 'Steelcase Gmbh')` | Match (`True`, suffix/case normalized -> `steelcase`) |
| B1-05 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Italy', 'Unknown Co')` | Mismatch (`False`, `BLOCKED` `ORIGIN_MISMATCH`) |
| B1-06 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Germany', None)` (no manufacturer) | `FACTORY_NOT_SPECIFIED` (`WARNING`, non-blocking manual review) |
| B1-07 | `[{'factory': 'Steelcase KG', 'country': 'Germany'}]` | `('Germany', 'Steel')` (misleading substring) | Mismatch (`False`, `BLOCKED` `ORIGIN_MISMATCH`) |
| B1-08 | `[{'country': 'China'}]` (country-only approved entry) | `('China', None)` or `('China', 'Any Factory')` | Country-only legacy match preserved + `WARNING` alert |

---

### `A3` HS Code Matching (`ai_reconciliation_matcher.py` & `_match_hs_code`)
Normalize by stripping dots and spaces (digits only). No 6-digit truncation.

| ID | HS A (Invoice) | HS B (B/L) | Expected Status / Level / Code |
|---|---|---|---|
| A3-01 | `"4820.50.0000"` | `"4820500000"` | `MATCH`, `NONE` |
| A3-02 | `"4820500000"` (10d) | `"482050000"` (9d) | `WARNING`, code `HS_LENGTH_MISMATCH`, message names both `"4820500000"` & `"482050000"` |
| A3-03 | `"4820500000"` | `"4820990000"` (diff in first 8) | `MISMATCH`, `WARNING` (non-blocking) |
| A3-04 | `"4820500010"` | `"4820500020"` (diff in 9-10 only) | `WARNING` (non-blocking) |
| A3-05 | `"4820.50.00.00"` | `"482050"` (10d vs 6d full prefix) | `WARNING`, code `HS_LENGTH_MISMATCH` |

---

### `A4` Document Weight Comparison (Zero Tolerance)
Normalize numeric formatting (e.g. `"4,197.28 KG"` -> `4197.28`). Zero tolerance, no `round` swallowing small diffs.

| ID | Doc 1 Weight | Doc 2 Weight | Expected Output |
|---|---|---|---|
| A4-01 | `4197.28` | `"4,197.28 KG"` | `PASS` / `MATCH`, `NONE` (0 warnings) |
| A4-02 | `4197.28` | `4197.38` (`0.10` kg diff) | `WARNING` (non-blocking), code `WEIGHT_DIFF`, mentions `4197.28`, `4197.38`, and `0.1` / `0.10` |
| A4-03 | `4000.00` | `4000.01` (`0.01` kg diff) | `WARNING` (non-blocking), code `WEIGHT_DIFF` |

---

### `A5` Line-Item Weight Sum vs Header Total Weight (Zero Tolerance)
Compare sum of line item weights (when line items with weights exist) against same document's header total weight, zero tolerance.

| ID | Document Header Weight | Line Item Weights | Expected Output |
|---|---|---|---|
| A5-01 | `4,197.28` | `[31.77, 2478.75, 1637.76, 49.10]` (sum `4,197.38`) | `WARNING` (non-blocking), difference `0.10` noted |
| A5-02 | `4,197.38` | `[31.77, 2478.75, 1637.76, 49.10]` (sum `4,197.38`) | `PASS` / `MATCH`, `NONE` |

---

### `A7` Document Date Validation (Replacing `date_ok = True`)
Injectable `reference_date` (default `date.today()`). Preserves existing `CHK_DATES` matrix/warning schema.

| ID | Invoice Date | B/L Date | `bl_status` | `reference_date` | Expected Output |
|---|---|---|---|---|---|
| A7-01 | `"2026-10-10"` | `"2026-10-14"` | `FINAL` | `2026-11-24` | `PASS` (`NONE`) |
| A7-02 | `"NOT-A-DATE"` | `"2026-10-14"` | `FINAL` | `2026-11-24` | `WARNING` (unparseable date) |
| A7-03 | `"2026-10-10"` | `"05-12-2026"` | `FINAL` | `2026-11-24` | `WARNING` with `DATE_AMBIGUOUS` AND `DATE_IN_FUTURE` |
| A7-04 | `"2026-10-10"` | `"2026-12-05"` | `FINAL` | `2026-11-24` | `WARNING` `DATE_IN_FUTURE` (ISO unambiguous, future) |
| A7-05 | `"2026-10-10"` | `"2026-12-05"` | `DRAFT` | `2026-11-24` | `INFO` `DATE_IN_FUTURE` (non-blocking info for DRAFT B/L) |
| A7-06 | `"2026-10-20"` | `"2026-10-14"` | `FINAL` | `2026-11-24` | `WARNING` (invoice date after shipping date) |
| A7-07 | `"2026-10-10"` | `"25/11/2026"` | `FINAL` | `2026-11-24` | `WARNING` `DATE_IN_FUTURE` ONLY (day `25 > 12`, NOT `DATE_AMBIGUOUS`) |

---

## Stage 3: Golden Cases & Injection Suite Expectations
- **Tarkett Golden Case 1:** Detects A3 (`HS_LENGTH_MISMATCH`: `4820500000` vs `482050000`), A4 (`WEIGHT_DIFF`: `4197.28` vs `4197.38`), A5 (Invoice line items `4197.38` vs header `4197.28`), and A7 (`DATE_AMBIGUOUS` & `DATE_IN_FUTURE` on `"05-12-2026"`).
- **Steelcase Golden Case 2 & Phase 0 Cases A/E:** Valid registered factory + country passes; wrong factory in Germany blocked; expired Decree 43 / White List blocked / denied ILAC exemption.
- **Injection Suite Clean Baseline:** 0 discrepancies, 0 warnings, 0 false alarms (`COMPLIANT` / `FULLY_MATCHED`).
