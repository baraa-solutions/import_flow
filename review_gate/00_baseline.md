# Phase 0 Baseline Report: Pre-Deploy Gate

**Date:** 2026-11-22  
**Worktree:** `F:\wt-gate`  
**Branch:** `feat/pre-deploy-gate`  
**Git HEAD:** `6cc36158d4d70d903ab5c110e71d7825b90cda9a`  
**Git Working Tree Status:** Clean (`nothing to commit, working tree clean`)  

---

## 1. Tool Availability Matrix

| Tool | Status | Version / Path |
|---|---|---|
| `gitleaks` | **missing** | Not found on PATH |
| `flutter` | **available** | Flutter 3.44.6 (`C:\flutter\bin\flutter.bat`) |
| `dart` | **available** | Dart 3.12.2 (`C:\flutter\bin\dart.bat`) |
| `ISCC` (Inno Setup) | **missing** | Not found on PATH or standard program files |
| `pip-audit` | **available** | pip-audit 2.10.1 (`F:\wt-gate\.venv\Scripts\pip-audit.exe`) |
| `ruff` | **missing** | Not installed in environment |
| `mypy` | **missing** | Not installed in environment |
| `flake8` | **missing** | Not installed in environment |
| `python` (venv) | **available** | Python 3.12.10 (`F:\wt-gate\.venv\Scripts\python.exe`) |

---

## 2. Gate Baseline Output: `--target backend`

Executed command:
`.\.venv\Scripts\python.exe scripts/ci/pre_deploy_gate.py --target backend`

### Output Table
```text
==========================================================================================
                 IMPORTFLOW PRE-DEPLOY GATE REPORT [TARGET: BACKEND]
==========================================================================================
#   | Check                    | Status         | Details / Reason
----+--------------------------+----------------+-----------------------------------------
1   | Environment Variables Is | [ PASS ]       | .env safely untracked in git, .env.example verified with man
2   | Secret Keys & Credential | [ WARN ]       | gitleaks binary not found on PATH; fallback regex scan passe
3   | Production Release & Deb | [ PASS ]       | DEBUG defaults to False, dev auth bypass disabled by default
4   | Database Migrations & Sc | [ WARN ]       | Alembic single head OK (c1a2b3d4e5f6). Temporary drift excep
5   | Dependency Vulnerabiliti | [ PASS ]       | Zero dependency vulnerabilities (pip-audit clean); Stage 2 R
6   | Guard Tests & Contract C | [ WARN ]       | Guard tests passed (1445/1447), but full project test suite 
7   | Reverse Proxy & Transpor | [ WARN ]       | Live TLS endpoint cannot be probed in offline/local CI envir
8   | Structured Logging & Sen | [ WARN ]       | Logging framework configured; automated token/password maski
9   | Health Check & External  | [ WARN ]       | In-process /health route verified in main.py, but external A
10  | Automated Backup & Safe  | [ PASS ]       | Automated pre-update backup hook verified in modules/app_upd
------------------------------------------------------------------------------------------
Summary: PASS=4, WARN=6, FAIL=0, N/A=0, SKIP=0 (Strict: False)
FINAL VERDICT: PASSED
==========================================================================================
```

---

## 3. Gate Baseline Output: `--target client`

Executed command:
`.\.venv\Scripts\python.exe scripts/ci/pre_deploy_gate.py --target client`

### Output Table
```text
==========================================================================================
                 IMPORTFLOW PRE-DEPLOY GATE REPORT [TARGET: CLIENT]
==========================================================================================
#   | Check                    | Status         | Details / Reason
----+--------------------------+----------------+-----------------------------------------
1   | Environment Variables Is | [ PASS ]       | Client installer script excludes .env and distribution is st
2   | Secret Keys & Credential | [ WARN ]       | gitleaks binary not found on PATH; fallback regex scan passe
3   | Production Release & Deb | [ SKIP ]       | Client release binary not built yet (frontend.exe not found 
4   | Database Migrations & Sc | [ SKIP ]       | Client distribution artifacts not built yet (dist/ does not 
5   | Dependency Vulnerabiliti | [ SKIP ]       | Client build artifact directories ('dist/Sorour_Logistics_St
6   | Guard Tests & Contract C | [ WARN ]       | flutter analyze was not executed (frontend/.dart_tool depend
7   | Reverse Proxy & Transpor | [ WARN ]       | Client source enforces HTTPS patterns (no unencrypted extern
8   | Structured Logging & Sen | [ WARN ]       | Client console logging cannot be conclusively verified witho
9   | Health Check & External  | [ WARN ]       | Client-side Crash Reporting / Sentry Flutter not configured;
10  | Automated Backup & Safe  | [ PASS ]       | Installer rollback and atomic pre-install database backup ho
------------------------------------------------------------------------------------------
Summary: PASS=2, WARN=5, FAIL=0, N/A=0, SKIP=3 (Strict: False)
FINAL VERDICT: PASSED
==========================================================================================
```

---

## 4. Key Observations & Zero-Tolerance Targets

1. **WARN & SKIP outcomes**: Currently 6 WARNs on backend and 5 WARNs + 3 SKIPs on client. Under Zero-Tolerance rules, WARN and SKIP cannot exist as passing outcomes. Every check must evaluate to **PASS** (verified by real execution evidence) or **FAIL** (with precise actionable reason).
2. **Missing tools / artifacts**:
   - `gitleaks` missing -> must FAIL with clear install instructions.
   - Missing client build artifacts (`frontend.exe`, `dist/`) -> must FAIL with "build not available", never SKIP.
   - Missing Sentry DSN / APM or TLS live probe -> must FAIL requiring OWNER DECISION, never WARN.
3. **Strict mode**: Currently `Strict: False` permits WARNs and SKIPs to pass. All non-strict paths must be eliminated; exit code 0 is only returned when all 10 checks PASS.
