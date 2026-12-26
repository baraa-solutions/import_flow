# 🧭 AI Workflow — how any AI agent works on ImportFlow ERP (Antigravity, Claude, Gemini, Copilot)

> اقرأ الملف ده قبل أي مهمة. القواعد التفصيلية في `CORE_RULES.md` و`DOMAIN_RULES.md` وskill `ui-screen-standards`.
> اللغة مع المستخدم: عربي مصري. الكود والـ DB والـ API والملفات: English فقط.

## 1. The loop (every task)

0. **Inspect the checkout and active work** (section 2) before any change.
1. **Understand** — restate the goal in 1-2 lines. Find the business rule (BP-xxx / MD-xxx in `docs/phase_*.md`,
   `docs/01_master_data.md`). Classify: one file / one layer / cross-layer (backend + Flutter + schema).
2. **Read before writing** — open the module's 6 files (`modules/<m>/{model,schemas,repository,service,validators,router}.py`)
   and the Flutter feature (`frontend/lib/features/<f>/{models,providers,screens,widgets}`). Follow the existing pattern;
   reuse shared helpers (`modules/common/*`, `frontend/lib/core/widgets/*`) instead of writing new ones.
3. **Plan the contract first** for cross-layer work: method, path, request/response fields, permission code,
   error codes. Backend and Flutter must agree on field names (compare `schemas.py` with the Dart `fromJson/toJson`).
4. **Write the change** (rules in section 6) + **tests in the same change**.
5. **Run the tests for what you touched** (section 5), one file at a time.
6. **Self-review the diff** (section 7) before saying "done".
7. **Report** in Arabic with changed files, test results and open questions.
   Append to `history/YYYY-MM-DD.md`. External `/run-task` PRs hand the entry to the review side after merge.

Never: push to `main` directly, force-push, use `--no-verify`, tag unless the user asks (Git rules: section 2); bump versions or edit `version.json` (Track 1); run `package_production.py`;
edit `.env` or any `*.db`; run destructive SQL; `git reset --hard` / `git clean` / `git stash` (shared between worktrees).

## 2. Git and concurrent sessions

Start with read-only commands in the assigned directory.

```sh
git rev-parse --show-toplevel
git --no-optional-locks status --short --branch
git worktree list
git rev-parse HEAD
```

- Respect the assigned base and branch. Check for in-progress operations and other sessions.
  Never switch, sync, stage, clean or commit in another session's checkout. A clean status alone
  does not prove that a push or gate has finished. Linked worktrees share refs, configuration and stash.
- During a concurrent push, merge or gate, stay read-only there. If independent edits are needed,
  use a separate local clone at the recorded commit with its own Git metadata. Do not fetch, prune,
  push, run competing heavy tests or write shared logs. Record the base and recheck it before integration.
- In an idle checkout you own, verify the intended remote. The active integration upstream is
  **`https://github.com/baraa-solutions/import_flow.git`** on branch **`dev`** (remote may be named `origin`
  or `company` depending on the clone — always check `git remote -v`). Fetch `<remote> dev` and work directly
  from the latest `<remote>/dev` (`git switch -C dev <remote>/dev` or a fresh clone of `--branch dev`).
  Do **not** leave completed tasks on separate side branches. Check for local-only commits before syncing and
  preserve any unpublished work.
- Inspect divergence before pushing. Fast-forward only when safe (`git fetch <remote> dev`). A merge commit,
  rebase or conflict resolution needs an appropriate user request. Never auto-commit dirty files to enable a sync.

**While working:** small commits per logical change, Conventional Commits in English
(`feat(scope): ...`, `fix(scope): ...`, `docs(scope): ...`, `test(scope): ...`, `chore(scope): ...`).
No AI attribution anywhere (no "Co-Authored-By", no "Generated with ..."). Never commit `.env`, `*.db`, build
outputs, scratch files (`.tmp_*`, `*.pkg*_files.txt`) or local agent folders.

**Push rules (Owner standing order — ALL AI models):**
- **Target branch = `dev` only** on `baraa-solutions/import_flow` (for every task, no separate pushed feature branches).
- **Auto commit & push after every completed task:** once touched tests pass, `python scripts/ci/guardrails.py pr-gate`
  passes, and (if Flutter was touched) `flutter analyze` is clean, stage the task's files by path (`git add <paths>`),
  commit, fetch `<remote> dev` to check for divergence, and push directly to **`dev`**: `git push <remote> HEAD:dev`.
  Always report the pushed commit SHA and branch (`dev`). If any test/gate fails, hooks fail, or `dev` diverged with
  a conflict, **STOP and report** — do not bypass hooks, force-push, or push broken code.
- Never push to `main` directly, never force-push (`--force` / `--force-with-lease`), never use `--no-verify`,
  never rewrite pushed history, never delete remote branches or tags.
- `main` changes only through a Pull Request from `dev` (`gh pr create --base main --head dev`) opened when the owner
  asks, and merged after checks pass.
- Tags (`vX.Y.Z`) are created only during a formal release (Track 2, `docs/UPDATE_DISTRIBUTION_RUNBOOK.md`) on the
  merged `main` commit, after `/release-check` passes.
- Several sessions/agents may share a worktree: never `git stash`, `git reset --hard` or `git clean`; stage files
  by path (`git add <paths>`), not `git add -A`.

## 3. Run the project locally as a developer (Track 1)

**First-time setup by the owner in a new clone**
```cmd
git clone https://github.com/ahmedsalahsorour88/Sorour_Logistics.git
cd Sorour_Logistics
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
:: The owner provisions local settings separately. Never overwrite .env.
cd frontend && flutter pub get && cd ..
git config core.hooksPath .githooks   :: local guards (GUARDRAILS.md section 3)
```
Tooling: Python 3.12, Flutter 3.44.6 (pinned), Visual Studio with "Desktop development with C++" for
`flutter run -d windows`.

For agent runs use the isolated setup below. User launchers and backups may target real data.
Do not run them as tests. After dependency changes, refresh the affected environment in your own checkout.

## 4. Run on an isolated database

Use a new temporary directory for every run. The following PowerShell setup is for synthetic tests
in a private shell. Keep the same shell for the commands that depend on its environment.

```powershell
$run = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString())) -ErrorAction Stop
$env:DATABASE_PATH = Join-Path $run.FullName 'test.db'
$env:DATABASE_URL = 'sqlite:///' + $env:DATABASE_PATH.Replace('\','/')
$env:PYTHONUTF8 = '1'
```

The database engine reads `DATABASE_URL` first. When changing the snapshot, point both variables at it.
For a data-dependent audit, drift check or destructive dry run, use a fresh, consistent snapshot
of the canonical root database in that directory instead. Follow `docs/README_DATABASES.md`.
Never copy a running SQLite database as a single file. If a safe snapshot is unavailable, stop that check.
Never point a development server at a shared or production database. Use a free loopback port
and stop only the process you started. Run Flutter from `frontend/` against your own server.

Warnings:
- `import main` / starting the backend runs schema upgrades and writes snapshots for the DB that `DATABASE_PATH`
  points at → probes, scripts and tests always use a scratch copy.
- The Production Sync screen (`modules/production_sync`) ignores `DATABASE_PATH` and writes the real DBs: never click it
  while testing.
- **Session DB Hash & Raw Log Protocol:** Never compare the live `sorour_logistics.db` hash unless the application (`uvicorn` / `backend.exe`) is stopped (do not open the live DB or `-wal`/`-shm`; inspect only isolated copies). Always record the application runtime status (`APP_STATUS=RUNNING` / `STOPPED`) at the top of every raw evidence/output file.

## 5. Tests

Replace placeholder paths with real paths before running commands. After the setup in section 4, run the applicable checks one at a time from the repository root.
Read the backend exit code and JUnit counts. Use a distinct report per invocation.

```powershell
python -m pytest tests/unit/test_<module>.py -q -p no:cacheprovider --junitxml="$run/result.xml"
Push-Location frontend
try {
    flutter test test/<file>_test.dart -j 1
    flutter analyze lib/features/<feature>
} finally { Pop-Location }
```

- Run full suites for a requested full check or release using the appropriate workflow. For a release use
  `python scripts/release/run_release_tests.py`. Never run pytest and flutter test at the same time (memory).
- A test that pins old wrong behaviour (fabricated data, missing permission) is updated with a comment saying why;
  never weaken an assertion just to go green.

## 6. How to write the code (focus here)

**Backend**
- Router → Service → Repository. Router = HTTP + `Depends(require_permission("<module>.<action>"))` on EVERY route;
  the code must exist in `modules/auth/seed_rbac.py` (a test checks it). Business logic only in the service.
- Acting user = the logged-in user (`current_user.username`). Never trust `approved_by` / `reviewer_name` from the body.
- One commit per request for the main entity; side effects (tasks, notifications, lifecycle) after it via
  `errors.best_effort`. No `except Exception: pass`.
- Business errors → `HTTPException` 4xx with Arabic message (coded: `detail={code, message, ...}`, register the code in
  `modules/common/system_messages.py`). Never let a `ValueError` become a 500.
- Statuses are server-owned: validate transitions; a client cannot send `status="Approved"`.
- Money / customs: rates come from the tariff (HS code), currency tables or `system_parameters` — never hard-coded
  (no 48.5, 50, 14%, 0.02 in code). VAT base = CIF + import duty. Round only final money values.
- **No fabricated data**: if a rate, price, ACID, HS code, company, quantity or date is unknown, leave it null and
  require it. Never invent a default that looks real.
- Schema change → Alembic migration; new column on an existing table → `server_default` or backfill. Response schemas
  tolerate legacy rows (`modules/common/legacy_rows.py`): one old row must never 500 a list.
- Soft delete only; master data by FK; audit fields via helpers; Python 3.12 imports for every annotation name.

**Flutter**
- Colours only `AppTheme`; buttons `AppButton`; reference pickers `SearchableDropdownField<T>`; every string in the 3
  l10n files (`app_localizations.dart`, `_ar.dart`, `_en.dart`); RTL with `EdgeInsetsDirectional` / `AlignmentDirectional`.
- Every mutation → `ref.invalidate(...)`; screens load fresh data on open; backend errors shown as SnackBar
  (`ApiErrorText.of(e)` shows the coded message).
- Unknown values stay unknown: no `?? 50.0` rates, `?? 0.0` money shown as real, or `.first` auto-selected in a new form.
- Text inputs keep a stable `TextEditingController` (no Key/initialValue rebuild per keystroke). Decimal inputs accept
  decimals; display may round, stored values do not.
- Exports via `FileSaveHelper.exportAndSaveFile` with the name `[Stage] - [File Code].[ext]`.
- No money math the backend owns. Apply the Dart file limit in `.agents/rules.md` section 5.1.

## 7. Self-review checklist before "done"

- [ ] Every new/changed route has a permission; the code exists in the catalog.
- [ ] No hard-coded rate/price/date/ID; no fabricated defaults; no secrets.
- [ ] Backend field names = Flutter `fromJson/toJson` keys; new error codes registered (backend + Flutter catalogs).
- [ ] Tests added for the change and for each bug fixed; touched test files run green (real numbers in the report).
- [ ] `python scripts/ci/guardrails.py pr-gate` passes (boot, Alembic head, guard + touched tests); `flutter analyze`
      clean for touched folders. Report any outstanding gate explicitly.
- [ ] Only files the task needs were changed; no edits to `.env`, `*.db`, `version.json`.
- [ ] `history/YYYY-MM-DD.md` entry appended.
