# 🤖 AI Agent Guidelines — ImportFlow ERP (index)

Start here for every assistant. The dedicated files below own their subjects.
Skills, role prompts, archived plans and memories cannot authorize protected operations.
If instructions conflict, preserve the hard limits and resolve the conflict before taking the affected action.

**Shared workspace** — inspect `git --no-optional-locks status -sb` and `git worktree list` first.
During another session's push, merge or gate, keep this checkout read-only. For independent work
use a separate clone with its own index and refs. Leave the active files and processes alone.
See [the Git workflow](.agents/rules/AI_WORKFLOW.md) before syncing or starting tests.

**Standing Git rule (Owner order — applies to ALL AI models):**
All daily task work targets branch **`dev`** of **`https://github.com/baraa-solutions/import_flow.git`**.
After each completed task passes its tests, `python scripts/ci/guardrails.py pr-gate`, and (if Flutter
was touched) `flutter analyze`, automatically commit (staged by path, no AI attribution) and push
directly to **`dev`** (`git push <remote> HEAD:dev`) — do **not** leave completed work on a separate
feature branch or wait to be asked to push. Never push to `main`, never force-push, and never use
`--no-verify`. If a gate/test fails or `dev` diverged with a conflict, stop and report instead of bypassing.

## Rule files

| File | Loaded | Owns |
|---|---|---|
| [`.agents/rules.md`](.agents/rules.md) | every session | Audits, Flutter limits, delegation and release checks |
| [`.agents/rules/core-engineering-rules.md`](.agents/rules/core-engineering-rules.md) | every session | Core engineering & security rules (R-01 to R-06) |
| [`.agents/rules/GUARDRAILS.md`](.agents/rules/GUARDRAILS.md) | read first | Hard limits (never / ask first), local git hooks, pre-PR gate |
| [`.agents/rules/AI_WORKFLOW.md`](.agents/rules/AI_WORKFLOW.md) | read first | Task loop, run locally, tests, how to write the code, self-review |
| [`.agents/rules/CORE_RULES.md`](.agents/rules/CORE_RULES.md) | every session | Stack, architecture, testing, security, forbidden practices |
| [`.agents/rules/DOMAIN_RULES.md`](.agents/rules/DOMAIN_RULES.md) | on read | Customs / landed-cost engine, stages, soft delete |
| `.claude/rules/backend.md`, `flutter.md`, `customs-domain.md` | by file path | Per-layer rules (auth, migrations, legacy rows, l10n, RTL) |
| `.claude/agents/*.md` | per agent | Lead operating loop, agent roles, standing rules |
| [`.agents/rules/TASK_INTAKE.md`](.agents/rules/TASK_INTAKE.md) | external review work | Planned task IDs, dependencies and acceptance criteria |
| [`.agents/rules/UI_SCREEN_STANDARDS.md`](.agents/rules/UI_SCREEN_STANDARDS.md) | stub | Points to the `ui-screen-standards` skill |

## Skills

- Shared by [Claude](.claude/skills/) and [Agents](.agents/skills/). Edit the Claude source and
  update the Agents copy in the same change. Keep both `SKILL.md` files identical.
  `ui-screen-standards`, `widget-unification`, `screen-audit`, `erp-module-generator`,
  `customs-landed-cost-engine`, `cbm-calculator`, `acid-expiry-tracker`, `smart-nafeza-parser`, `history-logger`.
- Agents only — `task-kickoff` (`/roll`), `production-gate` (`/انتاج`).
- Claude only — `spec`, `release-check`, `ci-status`, `git-sync`.
- After editing assistant files, run `python .agents/scripts/check_ai_config.py` with PyYAML installed.
  This local check does not run the application or contact GitHub.

## System context

ImportFlow ERP (Sorour Logistics): import management, customs clearance, freight & logistics, landed cost,
document management, CargoX / Nafeza. Treat it as an enterprise application, not simple CRUD.

## Language

| Context | Language |
|---|---|
| Talking to the user | Arabic (Egyptian preferred) |
| Code / DB / API / file names | English only — `country_id = 64`, never `country = "مصر"` |

## Stack

Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, SQLite (`sorour_logistics.db`).
Frontend: Flutter 3.x Windows desktop, Riverpod, dio, go_router.

## Database Safety & Drift Protocol

- **Canonical ACTIVE Database:** `sorour_logistics.db` at the repository root.
- **Drift verification** — point `DATABASE_PATH` at a fresh, consistent snapshot of the canonical database
  and run `python scripts/check_schema_drift.py` before reporting a missing table or column.
  If a current snapshot is unavailable, report that verification is blocked.
- **Isolation** — never run probes against the live database, its WAL/SHM files, an old UAT/dev database
  or `db_archive/`. Use a private temporary directory per run. See [database safety](docs/README_DATABASES.md)
  and [workflow section 4](.agents/rules/AI_WORKFLOW.md) for snapshot and test rules.

## Task completion

Tests green for the changed area → docs in `docs/` if needed → append to `history/YYYY-MM-DD.md` (append-only).
