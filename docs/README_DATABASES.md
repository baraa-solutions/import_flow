# ImportFlow ERP — Database Inventory & Safety Architecture

## 1. The Canonical ACTIVE Database

The ImportFlow ERP application is architected around **ONE canonical production SQLite database**:

```
Path: F:\Sorour_Logistics\sorour_logistics.db
Resolved URL: sqlite:///F:/Sorour_Logistics/sorour_logistics.db
Alembic Head: 31d07e809725
Tables: 172
```

### Environment Resolution Matrix

| Environment | Resolved Database Path | Mechanism / Source of Truth | Status |
|---|---|---|:---:|
| **Production / Default Desktop ERP** | `f:\Sorour_Logistics\sorour_logistics.db` | `utils.db_safety.default_db_path()` (`app_base_dir() / "sorour_logistics.db"`) | **ACTIVE** |
| **Alembic Migrations** | `f:\Sorour_Logistics\sorour_logistics.db` | `alembic/env.py` (`_database_url()` -> `database.database.DATABASE_URL`) | **ACTIVE** |
| **Test Environment (`pytest`)** | Temporary in-memory / temp dir (`importflow_test_db_*/test_session.db`) | `tests/conftest.py` (`Base.metadata.create_all` + `stamp_head`) | **ISOLATED FIXTURE** |
| **UAT (Staging / Verification)** | `f:\Sorour_Logistics\sorour_logistics_uat.db` | Historical file (Revision `a9c2e4f1b308`, 110 tables) | **STALE-COPY (Needs Archive)** |
| **Local Dev Copy** | `f:\Sorour_Logistics\dev_data\dev.db` | Referenced by stale `.env` (Revision `f6a7b8c9d0e1`, 113 tables) | **STALE-COPY (Needs Archive)** |

> [!CRITICAL]
> **Cardinal Rule for Developers & AI Agents:**
> **NEVER** audit, query, or dry-run against any `.db` file other than the ACTIVE database (`sorour_logistics.db`), and work only on isolated temporary copies (never open live `.db`, `-wal`, or `-shm` files).
> Never compare live `sorour_logistics.db` SHA256 hashes while the backend application (`uvicorn` / `backend.exe`) is running, and always record the app status (`RUNNING` / `STOPPED`) at the top of every raw evidence file.
> All secondary files in root, `dev_data/`, `uat/`, or `db_archive/` are historical snapshots with obsolete schemas.
> Auditing against stale files will produce **FALSE DEFECTS** (e.g. reporting missing tables or missing columns that already exist in the active schema).

---

## 2. Inventory of Database Files & Classification (Task 1A & 1B)

### Root & Operational Database Files

| Relative Path | Size | Last Modified | Tables | Alembic Rev | Key Rows (`files/po/sup/comp/f4`) | References | Classification | Recommended Action |
|---|:---:|:---:|:---:|:---:|:---:|---|:---:|:---:|
| `sorour_logistics.db` | 4.23 MB | 2026-11-21 | **172** | `31d07e809725` (HEAD) | `0 / 0 / 2 / 2 / 0` | `database.py`, `alembic.ini`, `db_safety.py` | **ACTIVE** | **KEEP AS LIVE PRODUCTION** |
| `sorour_logistics_uat.db` | 8.49 MB | 2026-09-19 | **110** | `a9c2e4f1b308` (58 behind) | `0 / 0 / 2 / 2 / N/A` | `prepare_uat_environment.py`, QA docs | **STALE-COPY** | **ARCHIVE to `db_archive/`** |
| `dev_data/dev.db` | 8.61 MB | 2026-10-06 | **113** | `f6a7b8c9d0e1` (50 behind) | `5 / 5 / 5 / 2 / N/A` | `.env` (`DATABASE_PATH`) | **STALE-COPY** | **ARCHIVE to `db_archive/`**; update `.env` |
| `sorour_logistics_OLD.db.db` | 10.32 MB | 2026-11-03 | **164** | `ee66aa77bb88` (13 behind) | `5 / 5 / 2 / 2 / 0` | Legacy restore scripts | **STALE-COPY** | **ARCHIVE to `db_archive/`** |
| `sorour_logistics_clean.db` | 4.22 MB | 2026-11-11 | **163** | `NO_ALEMBIC` (Missing rev) | `0 / 0 / 0 / 0 / 0` | `prepare_clean_production_database.py` | **STALE-COPY** | **ARCHIVE to `db_archive/`** |
| `importflow.db` | 2.25 MB | 2026-08-26 | **64** | `4e8d5e046be7` (67 behind) | `2 / 5 / 9 / 4 / N/A` | Pre-rebranding docs | **STALE-COPY** | **ARCHIVE to `db_archive/`** |
| `importflow_temp.db` | 0.05 MB | 2026-08-18 | **3** | `5cb3e798dae5` (66 behind) | `N/A / N/A / 0 / 0 / N/A` | Temp audit artifact | **AUDIT-ARTIFACT** | **ARCHIVE to `db_archive/`** |
| `temp.db` | 2.72 MB | 2026-10-10 | **119** | `e4f5a6b7c8d9` (51 behind) | `0 / 0 / 0 / 0 / N/A` | Temp audit artifact | **AUDIT-ARTIFACT** | **ARCHIVE to `db_archive/`** |
| `scripts/sorour_logistics_OLD.db` | 0.00 MB | 2026-10-20 | **0** | `EMPTY_FILE` | None | None | **AUDIT-ARTIFACT** | **ARCHIVE to `db_archive/`** |

### Backup Directory Files (`backups/`, 105 files)

All 105 files in `backups/` are governed by `utils/db_safety.py` under the strict retention protocol (R9):
- `daily_backup_*.db` (39 files): Rolling daily backups.
- `pre_migration_*.db` (23 files): Pre-migration snapshots created before running Alembic migrations.
- `auto_pre_upgrade_*.db` (16 files): Automated startup pre-upgrade snapshots.
- `sorour_logistics_*.db` (27 files): Historical snapshots taken before sync or pack actions.

**Classification:** **PROTECTED-BACKUPS** (Managed by `utils/db_safety.py`).
**Recommended Action:** **KEEP IN `backups/`** (Do NOT move; pruning handled automatically by `utils/db_safety.py`).

---

## 3. Schema Drift Checker (`scripts/check_schema_drift.py`)

A standalone, deterministic schema drift checker that compares SQLAlchemy models (`Base.metadata`) against any SQLite database in **strict read-only mode** (`mode=ro`).

### CLI Usage

```bash
# Check the active canonical production database (Standard mode)
python scripts/check_schema_drift.py

# Check in Strict mode (enforces exact type strings, zero extra tables/columns, all indexes and FKs)
python scripts/check_schema_drift.py --strict

# Machine-readable JSON output for CI / monitoring
python scripts/check_schema_drift.py --format json

# Check a specific database file (emits warnings if non-active or stale)
python scripts/check_schema_drift.py --db dev_data/dev.db
```

### Exit Codes
- `0`: No drift detected (or all documented differences are exempted in `schema_drift_ignore.txt`).
- `1`: Schema drift found (missing tables, missing columns, or nullability mismatches).
- `2`: Configuration / invocation error (missing file, cannot read SQLite).

### Ignore File Protocol (`scripts/schema_drift_ignore.txt`)
Documented intentional differences are recorded with mandatory comments:
```text
# Format: <category>:<target> # <mandatory explanation comment>
nullability:customs_tariffs.requires_decree_43 # Added as nullable in SQLite migration for legacy import compatibility; app defaults to False.
nullability:customs_tariffs.subject_to_goeic_inspection # Added as nullable in SQLite migration for legacy import compatibility; app defaults to False.
missing_index:inspection_requests.ix_inspection_requests_assessment_id # Non-blocking lookup index scheduled for migration consolidation
missing_fk:inspection_certificate_review_sessions.inspection_request_id->inspection_requests # Virtual FK enforced in service layer
```
