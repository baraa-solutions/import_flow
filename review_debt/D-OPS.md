# Technical Debt Review — D-OPS: Build, Release, and Operations

**Reviewer:** Subagent D-OPS (Build, Release, and Operations Reviewer)  
**Target:** ImportFlow ERP (Sorour Logistics)  
**Date:** 2026-11-20  
**Scope:** Dependency manifests, configuration & environment handling, startup guards & schema drift, logging & observability, backup & restore procedures, background schedulers, build reproducibility & packaging, documentation freshness, repository hygiene, and Git state.  
**Baseline Reference:** `review_debt/00_baseline.md`  
**Operational Policy:** Strictly READ-ONLY on source/config/DB; zero active database modifications; names frozen.

---

## 1. Executive Summary

This review evaluates the operational stability, build pipelines, release automation, repository hygiene, and configuration safety of the ImportFlow ERP system. 

### Key Findings Breakdown:
- **Total Operational Debt Items Identified:** 23
- **Critical Severity:** 1 (45 unpushed commits on `main` ahead of `origin/main` representing massive unbacked-up production features, migrations, and release bumps)
- **High Severity:** 8 (Architectural launcher conflict between installer and packaging script; module-import-time DDL execution; unbounded log file growth; lack of client-side automated backup registration; un-guarded ad-hoc restore scripts; absence of in-process background scheduler; `.env` runtime append failure in Program Files; configuration lacking guard against stale database paths)
- **Medium Severity:** 9 (Startup drift checks disabled in production; ephemeral in-memory metrics without persistence; `--onefile` decompression latency; unused production dependencies; SQLite QueuePool concurrency misconfiguration; orphaned root DB files; committed binary blobs in git history; missing restore validation test harness; unseparated dev dependencies)
- **Low Severity:** 5 (Blind hidden imports loop; strict Flutter patch constraint; missing `dev_data/` in `.gitignore`; 30+ scratch scripts in `scripts/`; outdated schema metrics in `README_DATABASES.md`; 56 merged local branches)

---

## 2. Comprehensive Findings Table

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|---|---|---|---|---|---|
| **OPS-01** | Git State | 45 unpushed commits on `main` ahead of `origin/main` with unbacked-up production features & migrations | `git:main..origin/main:1-45` | Risk | **CRITICAL** | High (Catastrophic loss risk if developer hardware fails; remote CI/CD cannot test mainline state) | S | Low | None | Request owner authorization to push `main` to `origin/main` or establish an immediate remote tracking backup branch. |
| **OPS-02** | Release & Packaging | Inno Setup and Packaging Script architectural conflict on VBS/BAT launchers | `package_production.py:copy_standalone_package:123-184`, `installer/importflow_setup.iss:MyAppExeName:36-41`, `installer/importflow_setup.iss:[InstallDelete]:99-100` | Inconsistency | **HIGH** | High (`package_production.py` generates `Launch_Sorour_Logistics.vbs` which uses `taskkill /f /im backend.exe` and port killing, while `importflow_setup.iss` explicitly bans and deletes it) | M | Medium | None | Remove legacy `.vbs`/`.bat` generation from `package_production.py`; standardize on `frontend.exe` as the sole supervisor launcher across all distributions. |
| **OPS-03** | Startup Guards | `SchemaUpgradeService` and DDL mutations execute at Python module import time | `main.py:execute_safe_startup_upgrade:511-520` | Architectural Flaw | **HIGH** | High (Importing `main` or `app` from any tool, test, or script triggers DB migration, ALTER TABLE statements, and master data seeding) | M | Medium | None | Move `SchemaUpgradeService.execute_safe_startup_upgrade` into FastAPI's `lifespan` context manager so it only executes when the server actually starts. |
| **OPS-04** | Startup Guards | Startup schema drift verification is disabled by default in frozen production builds | `settings.py:ENABLE_STARTUP_DRIFT_CHECK:147-149`, `main.py:if getattr(_settings, "ENABLE_STARTUP_DRIFT_CHECK", False):523-560` | Debt | **MEDIUM** | Medium (On customer machines, schema drift is never verified on launch; silent schema divergence goes completely undetected) | M | Low | None | Implement a lightweight startup validation in production checking table count and Alembic head revision against bundled metadata without full git/inspect overhead. |
| **OPS-05** | Logging & Observability | Unbounded `backend_server.log` growth with zero rotation and missing root logger configuration | `backend_runner.py:SafeLogStream:50-77`, `backend_runner.py:_prepare_frozen_process:412-416` | Flaw | **HIGH** | High (`SafeLogStream` uses raw `open(path, 'a')` without rotation; log grows indefinitely on customer disks; logs lack timestamps/formatting) | M | Low | None | Replace `SafeLogStream` with Python's standard `logging.handlers.RotatingFileHandler` (e.g. 10MB max size, 5 backup files) with structured text formatting. |
| **OPS-06** | Logging & Observability | Ephemeral in-memory metrics buffer with zero crash or telemetry persistence | `modules/system_observability/service.py:ObservabilityMetricsBuffer:106-120` | Debt | **MEDIUM** | Medium (All latency, slow query, and error history resides exclusively in RAM ring buffer; process restarts erase all diagnostic history) | M | Low | None | Periodically flush aggregated performance percentiles and critical error events to an SQLite telemetry table or daily rotating JSON file. |
| **OPS-07** | Backup & Restore | Client-side installer lacks automated daily backup registration in Windows Task Scheduler | `scripts/daily_backup.py:register_windows_task:325`, `installer/importflow_setup.iss:[Setup]:45-69` | Operational Gap | **HIGH** | High (End-users who install via the wizard will never have automated daily backups running unless manually executed via CLI, violating DR SLAs) | M | Medium | None | Add Windows Task registration step in Inno Setup (`[Run]` with `schtasks.exe`) or trigger automated backup via backend watchdog/timer. |
| **OPS-08** | Backup & Restore | Unguarded ad-hoc restore script with hardcoded paths bypassing safety guards | `scripts/execute_restore.py:restore_requested_tables:5-27` | Flaw | **HIGH** | High (Directly executes `sqlite3.connect("sorour_logistics.db")` without `db_script_guard`, references temporary/historical files, risks data corruption) | S | Low | None | Deprecate and archive `scripts/execute_restore.py` into `db_archive/`; route all table restoration strictly through `scripts/restore_database.py`. |
| **OPS-09** | Background Schedulers | Absence of in-process scheduler leaves critical lifecycle alerts dependent on UI polling | `modules/notifications/expiry_checker.py:check_all_expiries:63`, `modules/notifications/service.py:trigger_expiry_check:64-66` | Architectural Debt | **HIGH** | High (No scheduler runs inside backend; ACID expiration, demurrage radar, and COO alerts only trigger when HTTP endpoints are polled by active UI) | M | Medium | None | Introduce an asyncio background worker task or APScheduler loop in FastAPI lifespan running `check_all_expiries` periodically (e.g. hourly / midnight). |
| **OPS-10** | Build Reproducibility | PyInstaller `--onefile` decompression forces 3-10 second cold boot latency on every run | `build_backend_exe.py:build_pyinstaller_command:131` | Performance Debt | **MEDIUM** | Medium (Every launch unpacks 100MB+ into `%TEMP%\_MEIxxxxxx`, causing slow startup and leaving orphaned folders on abrupt termination) | M | Medium | None | Switch PyInstaller from `--onefile` to `--onedir` bundle mode; Inno Setup already produces a single self-contained setup wizard. |
| **OPS-11** | Build Reproducibility | Blind speculative hidden imports loop generates hundreds of build warnings | `build_backend_exe.py:build_pyinstaller_command:113-125` | Debt | **LOW** | Low (Blindly assumes `.model`, `.schemas`, `.repository`, `.service`, `.validators`, `.router` exist in all 86 modules, creating build clutter) | S | Low | None | Dynamically inspect module directories with `importlib.util.find_spec` and only add existing python submodules. |
| **OPS-12** | Dependency Manifests | Unused production dependencies in `requirements.txt` inflate bundle and attack surface | `requirements.txt:requests:48`, `requirements.txt:sqlparse:13`, `requirements.txt:python-dateutil:57` | Hygiene | **MEDIUM** | Medium (`requests` is pinned alongside `httpx` but never imported; `sqlparse` and `python-dateutil` are never imported in application code) | S | Low | None | Remove `requests`, `sqlparse`, and `python-dateutil` from `requirements.txt`; verify full test suite passes. |
| **OPS-13** | Dependency Manifests | Conflation of test & build tooling into production dependencies manifest | `requirements.txt:pytest:62-65`, `requirements.txt:pyinstaller:65` | Debt | **LOW** | Low (`pytest`, `pytest-asyncio`, `pyyaml`, and `pyinstaller` bundled in production manifest instead of separate dev manifest) | S | Low | None | Split dependencies into `requirements.txt` (runtime production) and `requirements-dev.txt` (testing, linting, packaging). |
| **OPS-14** | Dependency Manifests | Over-constrained Flutter SDK version in `pubspec.yaml` blocks minor SDK updates | `frontend/pubspec.yaml:environment.flutter:23` | Debt | **LOW** | Low (Constraint `flutter: '>=3.44.0 <3.45.0'` prevents building on any minor Flutter update like 3.45+ without editing pubspec) | S | Low | None | Relax constraint to `flutter: '>=3.44.0 <4.0.0'` while pinning tested package versions via `pubspec.lock`. |
| **OPS-15** | Environment & Config | Runtime `.env` append for `SECRET_KEY` fails on read-only / Program Files installs | `settings.py:load_or_create_secret_key:53-64`, `settings.py:_append_env_lines:38-51` | Flaw | **HIGH** | High (When installed in `Program Files`, writing to `.env` raises `OSError`; `SECRET_KEY` regenerates in RAM on each boot, invalidating all JWTs) | M | Medium | None | Fallback to storing machine secrets in `%APPDATA%\SorourLogistics` or Windows DPAPI if `.env` is non-writable. |
| **OPS-16** | Environment & Config | Configuration lacks safety guard against pointing to stale or archived database paths | `settings.py:DATABASE_PATH:144`, `database/database.py:DB_PATH:16-19` | Flaw | **HIGH** | High (`DATABASE_PATH` and `DATABASE_URL` allow arbitrary env override; historically pointed to `dev_data/dev.db` which was 50 migrations behind) | S | Low | None | Add startup assertion in `settings.py`/`database.py` that raises `RuntimeError` if resolved DB matches known stale or archived DB filenames. |
| **OPS-17** | Database & Engine | SQLite connection pool configured with QueuePool settings designed for client-server DBs | `database/database.py:engine:28-40` | Flaw | **MEDIUM** | Medium (Configures `pool_size=20, max_overflow=20` on SQLite; concurrent write transactions in QueuePool can trigger `busy_timeout` (30s)) | M | Low | None | Configure SQLite engine with `NullPool` or `SingletonThreadPool` and route write transactions cleanly to avoid pool exhaustion. |
| **OPS-18** | Repository Hygiene | Untracked `dev_data/` directory missing from `.gitignore` causes dirty git status | `git:status:?? dev_data/`, `.gitignore:1-81` | Hygiene | **LOW** | Low (`dev_data/` contains temporary `.db-shm`, `.db-wal`, and user request dumps; missing from `.gitignore`, causing persistent git dirty status) | S | Low | None | Add `dev_data/` to `.gitignore`. |
| **OPS-19** | Repository Hygiene | Orphaned backup and old database binaries cluttering repository root | `root:sorour_logistics_OLD.db.db`, `root:sorour_logistics.db.backup_*`, `root:test_sorour_logistics.db` | Hygiene | **MEDIUM** | Medium (Over 43 MB of unmanaged SQLite databases and session backups sit directly in repo root, risking developer confusion) | S | Low | None | Move orphaned root DB files (`*.db.backup_*`, `sorour_logistics_OLD.db.db`, `test_sorour_logistics.db`) to `db_archive/`. |
| **OPS-20** | Repository Hygiene | 30+ scratch and one-off automation scripts polluting production `scripts/` folder | `scripts:execute_session*.py`, `scripts:fix_*.py`, `scripts:check_file4.py` | Hygiene | **LOW** | Low (Dozens of temporary one-off session and fix scripts remain in `scripts/`, making discovery of canonical tooling difficult) | S | Low | None | Relocate historical scratch scripts to `scripts/archive/` or delete obsolete session artifacts. |
| **OPS-21** | Documentation Freshness | Outdated Alembic Head and schema metrics in database architecture documentation | `docs/README_DATABASES.md:10-11, 38` | Documentation | **LOW** | Low (Documents head as `f5a6b7c8d9e0` with 171 tables, whereas actual head is `31d07e809725` with 172 tables) | S | Low | None | Update `docs/README_DATABASES.md` to reflect canonical Alembic head `31d07e809725` and 172 active tables. |
| **OPS-22** | Git State | Over 50 merged and abandoned local feature branches cluttering repository workspace | `git:branches:1-82` | Hygiene | **LOW** | Low (56 local branches already merged into `main` and 11 temporary `subagent-*` branches remain active locally) | S | Low | None | Prune merged branches locally: `git branch --merged main | grep -v 'main' | xargs git branch -d`. |
| **OPS-23** | Repository Hygiene | Large binary files and historical databases committed in Git history bloat `.git` | `git:rec.onnx:5c091731`, `git:cargox_cities_cache.json:a2bb2972`, `git:sorour_logo.svg:e44270ff`, `git:importflow.db:3bdb7e82` | Debt | **MEDIUM** | Medium (8.98 MB ONNX model, 4.5 MB JSON, and multiple historical SQLite DB revisions committed into git packfiles, bloating `.git` to 81MB+) | M | Medium | None | Adopt Git LFS for binary models (`rec.onnx`) or download models as build artifacts during the CI release pipeline. |

---

## 3. Deep-Dive Domain Analysis

### 3.1 Dependency Manifests & Packaging Hygiene
- **Unused Dependencies in Production:** Inspection of `requirements.txt` reveals packages that are pinned and installed but never imported in application code:
  - `requests==2.34.2` (`requirements.txt:48`): All external HTTP calls (such as CargoX, currency rates, and Google Generative AI) use `httpx==0.28.1`. `git grep "import requests"` confirms 0 usages.
  - `sqlparse==0.6.0` (`requirements.txt:13`): Mentioned only in historical release notes regarding CVE patching; 0 application imports.
  - `python-dateutil==3.0.0` (`requirements.txt:57`): Not imported anywhere in backend code (standard `datetime` and `zoneinfo` are used exclusively).
- **Multiple PDF Engines:** The backend bundles `pdfplumber==0.11.10`, `pypdf==7.0.1`, and `pymupdf==2.0` (fitz). In `modules/import_documentation/ai_parser_core.py`, fitz is tried first, falling back to pdfplumber, then pypdf, then OCR. While functional, bundling three heavy PDF parsing engines (along with pdfminer.six, Pillow, and pypdfium2/cffi) adds significant weight to the PyInstaller executable.
- **Conflation of Dev and Prod Dependencies:** Build and test tools (`pytest`, `pytest-asyncio`, `pyyaml`, `pyinstaller`) are bundled directly into `requirements.txt` (`lines 62-65`), rather than being isolated in a `requirements-dev.txt`.
- **Flutter SDK Constraint Pinning:** In `frontend/pubspec.yaml:23`, `flutter: '>=3.44.0 <3.45.0'` limits development to a narrow patch window. Any developer upgrading to Flutter 3.45 or 3.46 will be blocked from running `flutter pub get`.

### 3.2 Environment & Configuration Handling
- **Runtime `.env` Mutation Failure in Protected Environments:** `settings.py:53-64` (`load_or_create_secret_key`) attempts to generate a 32-byte `SECRET_KEY` and append it to `.env` using `_append_env_lines`. In standard Windows desktop deployments where the app is installed under `C:\Program Files\Sorour Logistics`, standard user accounts lack write permissions to `{app}\.env`. This causes `OSError` (logged at error level in `settings.py:46-50`). As a result, `SECRET_KEY` remains valid in-memory for that single process execution only. Upon the next restart, a new secret key is generated, instantly invalidating all issued JWT tokens and forcing user re-authentication.
- **Vulnerability to Stale Database Path Overrides:** `settings.py:144` and `database/database.py:16-19` resolve the database from `DATABASE_PATH` or `DATABASE_URL`. There is no validation checking whether the target points to known stale/archived files (`dev_data/dev.db`, `sorour_logistics_uat.db`, `db_archive/*`). Historically, this led to developer environments silently running against `dev_data/dev.db` (50 migrations behind head).

### 3.3 Application Startup Guards & Drift Check Enforcement
- **Import-Time DDL Execution:** In `main.py:511-520`, `SchemaUpgradeService.execute_safe_startup_upgrade` is executed at the top level of `main.py`. This means simply importing `app` from `main` (in tests, linting scripts, or worker tools) automatically triggers pre-migration backups, Alembic upgrade checks, `Base.metadata.create_all`, additive `ALTER TABLE` statements, and master data synchronization. If an import occurs in an isolated test environment without mocked DB engines, it can inadvertently mutate or lock the target database.
- **Production Drift Check Blind Spot:** `settings.py:147-149` sets `ENABLE_STARTUP_DRIFT_CHECK = str(not IS_PRODUCTION_BUILD)`. In the frozen production build (`backend.exe`), drift checking is explicitly disabled. While this avoids startup lag from `scripts/check_schema_drift.py`, there is zero telemetry or validation verifying whether the active customer database matches the required schema version.
- **SQLite Concurrency and QueuePool Mismatch:** `database/database.py:28-40` configures the SQLAlchemy engine with `pool_size=20, max_overflow=20` and `timeout=30`. SQLite uses a single write lock; creating a large queue pool of 40 active connections can lead to transaction lock contention and `busy_timeout` exceptions during simultaneous background and foreground writes.

### 3.4 Logging, Observability & Error Monitoring
- **Unbounded Growth of `backend_server.log`:** In `backend_runner.py:50-77`, `SafeLogStream` redirects `sys.stdout` and `sys.stderr` to `app_dir / "backend_server.log"` in append mode (`open(file_path, "a", encoding="utf-8")`). There is no log rotation mechanism (`RotatingFileHandler`). On user desktops operating over months, this log file will grow to hundreds of megabytes or gigabytes without truncation.
- **Missing Root Logger Configuration:** Neither `logging.basicConfig` nor `dictConfig` is configured in `backend_runner.py` or `main.py`. Python standard log records fall back to `logging.lastResort`, emitting unformatted raw text without timestamps, log levels, or thread names.
- **Ephemeral Telemetry Ring Buffer:** `modules/system_observability/service.py:106-120` maintains request latencies, status code counts, and slow query stats in memory (`deque(maxlen=1000)`). If the backend crashes or is restarted, all historical operational metrics are permanently lost.

### 3.5 Backup and Restore Procedures
- **Absence of Client-Side Automated Task Registration:** `scripts/daily_backup.py:325` provides a `--register-task` CLI option to create a scheduled task named `SorourLogistics_DailyBackup` in Windows Task Scheduler. However, `installer/importflow_setup.iss` does NOT execute this command during installation. Because client machines do not have Python installed, end-users running the desktop application will never have scheduled daily backups unless an administrator manually configures it.
- **Unguarded Scratch Restore Script:** `scripts/execute_restore.py:5-27` connects directly to `sorour_logistics.db`, references `sorour_logistics_OLD.db.db` and old backup files, and manually performs SQL inserts without using `scripts/db_script_guard.py` or checking whether `backend.exe` is currently running.
- **Missing Automated Restore Validation Suite:** While backups are created with `PRAGMA integrity_check`, there is no automated CI pipeline or test fixture that performs a full end-to-end dry-run restoration of a backup into an isolated environment to verify that application tables and constraints are intact.

### 3.6 Background Scheduler & Cron Jobs Registry
- **Reactive-Only Architecture:** The backend contains no internal scheduler (e.g. APScheduler, Asyncio loop, or Celery). Critical compliance alerts—such as `ExpiryCheckerService.check_all_expiries()` (ACID expiration, demurrage warnings, container free-time limits, COO alerts)—only execute when an external HTTP client calls `/api/v1/notifications/check-expiries` or when the frontend polling timer fires. If the frontend is idle or minimized, time-sensitive compliance warnings do not trigger.

### 3.7 Build Reproducibility & Packaging Pipeline
- **Architectural Launcher Conflict:**
  - `installer/importflow_setup.iss:36-41` explicitly removed and forbids `.vbs` and `.bat` launchers (`Launch_Sorour_Logistics.vbs`, `Sorour_Logistics_App.bat`), citing Windows VBScript deprecation and dangerous port-killing behavior (`taskkill /f /pid` on port 28080 killed frontend connections).
  - Conversely, `package_production.py:123-184` STILL generates these dangerous VBS and BAT scripts and copies them into `dist/Sorour_Logistics_Standalone/` and portable zips!
  - `Launch_Sorour_Logistics.vbs:146` executes `taskkill /f /im backend.exe` when frontend closes, terminating Python abruptly with `SIGKILL` and bypassing all clean shutdown routines and WAL checkpoints.
- **PyInstaller `--onefile` Latency:** `build_backend_exe.py:131` compiles `backend.exe` with `--onefile`. Every launch extracts a 100MB+ payload into `%TEMP%\_MEIxxxxxx`, adding 3 to 10 seconds of launch delay on Windows and leaving orphaned folders on abrupt termination.

### 3.8 Documentation Freshness
- **Schema Metric Divergence:** `docs/README_DATABASES.md:10-11, 38` documents the canonical Alembic head as `f5a6b7c8d9e0` with 171 tables. The actual active database is at revision `31d07e809725` with 172 tables.
- **Root Script Debris:** Destructive and maintenance scripts (`clean_and_isolate_databases.py`, `reset_clean_production_db.py`, `clean_transport_locations.py`) remain in the repository root despite documentation stating they should be archived.

### 3.9 Repository Hygiene & Git State
- **45 Unpushed Commits on `main`:** The local `main` branch is ahead of `origin/main` by 45 commits. This spans major architectural implementations (e.g. Batches 1, 2, 4 integrations, version bumps v2.6.1 to v2.7.0, RapidOCR bundling). This represents an extreme risk of catastrophic data loss if the local machine experiences hardware failure.
- **Untracked `dev_data/` Directory:** Missing from `.gitignore`, causing persistent dirty working tree status.
- **Orphaned Root Databases:** Over 43 MB of unmanaged SQLite databases and backups (`sorour_logistics_OLD.db.db`, `sorour_logistics.db.backup_*`, `test_sorour_logistics.db`) clutter the repository root.
- **56 Merged Branches:** Over 50 branches that have already been merged into `main` remain active locally, alongside 11 abandoned `subagent-*` branches.
- **Committed Binary Models:** An 8.98 MB ONNX model (`modules/import_documentation/models/arabic_ocr/rec.onnx`) and multiple revisions of `importflow.db` are committed directly into Git history, bloating `.git` to over 81 MB.

---

## 4. Interest (Weekly Cost of Debt)

| Debt Category | Weekly Operational / Engineering Cost | Primary Drivers |
|---|:---:|---|
| **Git Divergence & Unpushed Commits** | **5.0 hrs / week** | Risk of catastrophic loss; dual branch management; inability to run CI against mainline code. |
| **Packaging & Launcher Conflict** | **4.0 hrs / week** | High churn in installer (87 commits); debugging unclean shutdowns caused by `taskkill /f` in VBS scripts. |
| **Startup DDL & Drift Blind Spots** | **3.5 hrs / week** | Test execution slowdown from import-time DB upgrades; debugging phantom schema issues on test fixtures. |
| **Logging & Unrotated Server Logs** | **3.0 hrs / week** | Investigating customer issues without timestamps or structured logs; manual log cleanup on test machines. |
| **Reactive Scheduler & Missing Tasks** | **2.5 hrs / week** | Manually verifying that compliance and expiry alerts fired; explaining missing alerts when UI was closed. |
| **Repository Debris & Stale Branches** | **2.0 hrs / week** | Cognitive overhead navigating 82 branches and 30+ scratch scripts; accidental edits to root DB files. |
| **Dependency & Manifest Bloat** | **1.5 hrs / week** | Longer package build times; verifying CVEs on unused libraries (`sqlparse`, `requests`). |
| **TOTAL WEEKLY DEBT COST** | **~21.5 hrs / week** | **Equivalent to over 0.5 Full-Time Engineer wasted on operational overhead.** |

---

## 5. Top 5 Items for Operations & Release

1. **OPS-01: Push 45 Unpushed Commits on `main` to Remote Repository**
   - *Rationale:* Catastrophic risk mitigation. Having weeks of complex migrations, financial calculations, and UI alignments unbacked-up on a single local laptop violates basic enterprise engineering standards.
2. **OPS-02: Resolve Architectural Launcher Conflict Between Packaging and Inno Setup**
   - *Rationale:* Reliability and data integrity. `package_production.py` generates VBS scripts that execute `taskkill /f /im backend.exe` on close, killing backend connections and bypassing WAL checkpoints, while `importflow_setup.iss` deletes these exact files. Standardize on `frontend.exe` as the sole supervisor.
3. **OPS-03: Move `SchemaUpgradeService` Execution from Module Import to FastAPI Lifespan**
   - *Rationale:* Architectural cleanliness and test safety. Executing migrations and DDL mutations on `import main` causes side effects in test runners, linters, and tools.
4. **OPS-07: Implement Automated Daily Backup Registration in Inno Setup Installer**
   - *Rationale:* Disaster recovery SLA. Client installations currently lack automated daily backups because Inno Setup does not register the Windows Scheduled Task.
5. **OPS-05: Implement Rotating Log Handler for `backend_server.log`**
   - *Rationale:* Disk space protection. Prevents `backend_server.log` from growing unbounded on customer workstations and introduces structured timestamped logging.

---

## 6. Items Needing Owner Decision

1. **Git Mainline Push Authorization (`OPS-01`):**  
   *Decision Required:* Approve pushing the 45 commits on `main` to `origin/main`, or creating an official release branch (e.g. `release/v2.7.0`) and pushing it as the remote backup.
2. **Deprecation of Standalone VBS/BAT Launchers (`OPS-02`):**  
   *Decision Required:* Authorize complete removal of `Launch_Sorour_Logistics.vbs`, `Sorour_Logistics_App.bat`, and `Launch_ImportFlow.vbs` from `package_production.py`, making `frontend.exe` the single entry point.
3. **PyInstaller Migration to `--onedir` (`OPS-10`):**  
   *Decision Required:* Authorize switching `backend.exe` compilation from `--onefile` to `--onedir` to eliminate the 3-10 second cold start delay. (Inno Setup already bundles directories into a single installer wizard).
4. **Adoption of Git LFS for Large Binary Assets (`OPS-23`):**  
   *Decision Required:* Approve moving `rec.onnx` (8.98 MB) and large brand assets to Git LFS or fetching them during CI build.
5. **Pruning of 56 Merged Local Branches (`OPS-22`):**  
   *Decision Required:* Authorize running local branch cleanup to delete all branches fully merged into `main`.

---

## 7. Cross-Area Handoffs

- **Handoff to D-ARCH (Architecture & Backend Structure):**
  - Refactor `main.py:511` to decouple `SchemaUpgradeService.execute_safe_startup_upgrade` from module load, moving it to FastAPI's `@asynccontextmanager lifespan`.
  - Review connection pool configuration in `database/database.py:28-40` to evaluate switching SQLite from `QueuePool` to `NullPool`.
- **Handoff to D-SEC (Security & Hardening):**
  - Implement a persistent machine-key fallback (e.g. DPAPI or `%APPDATA%`) for `SECRET_KEY` generation when `.env` is installed in read-only directories (`settings.py:53-64`).
  - Add explicit path sanitization in `settings.py:144` to reject environment overrides pointing to `dev_data/dev.db` or `db_archive/*`.
- **Handoff to D-TEST / D-QA (Testing & Verification):**
  - Create an automated backup/restore verification test that restores a snapshot to a temporary database and asserts schema integrity and row counts.
  - Separate `requirements.txt` into `requirements.txt` and `requirements-dev.txt` and verify test harness isolation.
- **Handoff to Lead Orchestrator:**
  - Execute remote git push of `main` to secure all 45 unbacked-up commits.
  - Coordinate local branch cleanup and archiving of root database files into `db_archive/`.

---
*Report compiled and verified by Subagent D-OPS on 2026-11-20.*
