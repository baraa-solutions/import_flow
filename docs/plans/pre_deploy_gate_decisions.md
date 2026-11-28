# Pre-Deploy Verification Gate: Owner Decisions (D1 & D2)

**Document Reference:** `docs/plans/pre_deploy_gate_decisions.md`  
**System:** ImportFlow ERP (Sorour Logistics)  
**Branch:** `feat/pre-deploy-gate`  
**Owner Decision Date:** 2026-11-23  

---

## Decision D1: Removal of External APM / Sentry Requirement

### Policy Change
Check #9 has been redefined across backend and client tracks as **"Health and Local Observability"** (`9_MONITORING`). The mandatory requirement for an active external error reporting service (`SENTRY_DSN`) is officially removed.

### Architectural Justification
ImportFlow ERP operates as an on-premise Windows desktop application (Flutter Windows desktop frontend communicating with a local loopback FastAPI Python backend on `127.0.0.1`). In this desktop operating model:
1. End-user laptops and workstation machines operate inside corporate intranets without outbound arbitrary telemetry access or persistent remote device connectivity.
2. In-process health verification via `GET /health` (returning HTTP 200 with complete diagnostics) combined with structured local logging (`ObservabilityMiddleware`, `SensitiveDataMaskingFilter`, and native `metrics_buffer`) provides complete in-situ observability without external third-party dependencies.
3. If centralized remote error collection or crash telemetry is required in a future release, this requirement must be reviewed and explicitly reintroduced with strict scrubbing policies.

### Gate Verification Implementation
- Backend executes `GET /health` via `TestClient(main.app)` and asserts HTTP 200 with status fields.
- Backend verifies `ObservabilityMiddleware`, `SensitiveDataMaskingFilter`, and `metrics_buffer` are active in `main.app`.
- Backend verifies sensitive data masking streams mask tokens and passwords.
- Client verifies global error handling boundaries (`FlutterError.onError`, `PlatformDispatcher.instance.onError`, `ProviderScope`) and local logging services in `frontend/lib/main.dart`.
- Unit tests enforce that Check #9 fails if `/health` fails or if masking/handlers are missing.

---

## Decision D2: Desktop Transport Policy Redefinition

### Policy Change
Check #7 has been redefined as **"Desktop Transport Policy"** (`7_HTTPS`). The legacy `GATE_LIVE_HTTPS_URL` probe parameter is permanently deprecated and removed from gate scripts and CI workflows.

### Architectural Justification
- The backend server is strictly a desktop-local daemon binding to `127.0.0.1`.
- Binding to `0.0.0.0` or `::` is prohibited to prevent exposing the desktop daemon to local networks.
- All outbound external requests (Auto-update distribution host, CargoX, Nafeza, exchange rate APIs) must be strictly encrypted via `https://`. Plain `http://` is forbidden except for loopback addresses (`127.0.0.1` and `localhost`).

### Validity Condition
> **IMPORTANT:** This transport verification policy is valid **ONLY** while ImportFlow ERP remains a desktop-only application with an internal loopback backend. If the backend is ever decoupled and deployed on a shared or remote server, Check #7 must be redefined to enforce mandatory TLS certificates, reverse proxies, and mutual TLS authentication.

---

## Decision D3: Refresh Tokens Temporary Drift Exception Protocol (بانتظار موافقة المالك / Pending Owner Approval - Option b)

**Status:** بانتظار موافقة المالك (Pending Owner Approval)  
**Date of Decision Draft:** 2026-11-23  
**Literal Protocol:**
> "If the active DB in the repo is un-migrated, document why the gate passes on a migrated copy (check #4) but check #6 (full tests) hits the un-migrated active DB; decide either (a) apply the migration to the active DB if allowed, OR (b) keep the entry documented with its exact removal condition and fail if it stays after merge. If Rule 5 forbids touching the active DB, option (b) is the ONLY compliant path."

### Implementation under Option (b):
1. **Rule 5 Compliance:** Rule 5 strictly forbids modifying or migrating the active database (`sorour_logistics.db`) on development branches. The active DB remains at revision `31d07e809725`.
2. **Pending Migration Documentation:** The line `missing_table:refresh_tokens` is preserved in `scripts/schema_drift_ignore.txt` strictly as a pending migration exception for unmigrated active DB under Option (b).
3. **Mandatory Removal Timing (Release Step for Owner):** إزالة سطر `missing_table:refresh_tokens` من `scripts/schema_drift_ignore.txt` تتم حصراً عند تطبيق الميجريشن `c1a2b3d4e5f6` على القاعدة الحية (`sorour_logistics.db`) كخطوة release يدوية للمالك، وليس عند دمج الكود في git (code merge into main does not migrate the live database). الحالة تبقى صراحة "بانتظار موافقة المالك".
4. **Programmatic Fail-Closed Gate:** Check 4 in `scripts/ci/gate_checks/backend_checks.py` inspects the database prior to upgrade (`stale_pre`). Once migration `c1a2b3d4e5f6` is applied to the active DB (table `refresh_tokens` exists) and the ignore line remains, Check 4 **FAILS immediately** with:
   `scripts/schema_drift_ignore.txt contains ignore entry for already-migrated table(s): ['missing_table:refresh_tokens']. Ignore entries for applied migrations must be removed immediately.`
5. Verified by automated unit tests in `tests/unit/test_pre_deploy_gate.py`.

---

## Technical Note: File Permissions on Windows (SID Allowlist vs POSIX 0o600)
- **Clarification:** Any historical reference to POSIX `0o600` octal file permissions was outdated and superseded. On Windows desktop environments, file access security for sensitive assets (`.env`, secrets, databases) is enforced via Windows Security Identifier (SID) allowlists (`SYSTEM`, `Administrators`, and Current User SID `S-1-5-...`).
- **Separation of Concerns:** Decision D3 relates strictly to SQLite schema migration drift timing for `refresh_tokens`. There is zero connection or overlap between D3 database migration exceptions and Windows filesystem permission enforcement.

---

## Decision D4: SQLite Yearly Sequence Write-Lock (`BEGIN IMMEDIATE`) & Known Constraints

**Owner Decision Date:** 2026-11-28  
**Branch / Scope:** `fix/sequence-concurrency` (`modules/common/sequence_generator.py`)

### Policy & Accepted Latency Constraint
- `next_yearly_code` acquires SQLite's `BEGIN IMMEDIATE` write lock (`_acquire_sqlite_write_lock`) when `acquire_lock=True` and no DB transaction is active yet, deliberately serializing concurrent writers in WAL mode (`PRAGMA busy_timeout = 30000`) to eliminate `IntegrityError` code collisions.
- **Measured `p95` constraint:** Under a 10-thread concurrent `POST /api/v1/smart-tasks` benchmark, observed **`p95 = 270ms`** (`147ms` in an earlier run) due to intentional write serialization.
- **Standard preserved:** The performance bar **`p95 < 250ms` is NOT lowered or modified**; the `270ms` measurement under 10 concurrent writers is recorded as a known constraint.
- **Read-only preview exclusion:** Read-only previews must pass `acquire_lock=False` (`get_closure_precheck_service` in `modules/file_closure/file_closure_audit_service.py:164` -> `modules/file_closure/repository.py:13` `generate_closure_code`) so `GET /closure-precheck/{import_file_id}` never acquires a SQLite write lock.

### Known Multi-Table / Early-Lock Call Sites (Accepted As-Is; Not Reordered)
An AST/code audit of all 47 production `next_yearly_code` call sites confirmed **0 external I/O** calls and **no >1s work** inside `BEGIN IMMEDIATE` transactions under normal conditions. The following 6 callers hold `BEGIN IMMEDIATE` across local multi-table DB work or pre-commit calculations and are accepted by owner decision without reordering:

1. `modules/original_documents_collection/service.py:497` (`save_or_upsert_collection_session` — updates `ImportFile`, closes `SH-04` `SmartTask`s, calls `dca_service.upsert_original_documents_approval(..., commit=False)`, and calls `advance_lifecycle_step_service` before commit).
2. `modules/docs_customs_approval/service.py:1078` (`create_customs_approval_session_service` — when `is_draft=False`, evaluates `find_payment_gate_block`, updates `ImportFile`, and calls `transition_stage_activity_service` / `advance_lifecycle_step_service` before commit).
3. `modules/vessel_tracking/service.py:808` (`confirm_vessel_port_arrival` — initializes `CustomsClearanceRecord` code prior to `DemurrageTracking` recalculation / auto-provisioning and SQLite FX lookup before commit).
4. `modules/financial_settlement/actual_settlement_service.py:1396` (`add_with_new_code` — updates `ItemPriceHistory`, runs `resolve_fob_valuation`, updates `ImportFile` and `SmartTask`s, and adds `SystemNotification` before `db.commit()`).
5. `modules/cbm_calculator/service.py:391` (`clone_cbm_calculation` — calls `generate_calc_code` prior to duplicate check and `compute_items_and_totals` CPU arithmetic before commit).
6. `modules/import_files/import_file_lifecycle_service.py:770` (`create_import_file_service` — calls `generate_import_file_code` prior to formula calculations and `payment_term_from_purchase_orders` lookup before `create_import_file` commit).
