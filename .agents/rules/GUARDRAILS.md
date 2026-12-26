# 🛡️ Guardrails — hard limits for every AI agent (Antigravity, Gemini, Copilot, Claude)

> These are not suggestions. The owner merges only PRs whose `PR Checks` are green and whose diff respects these
> rules; breaking them only gets the PR sent back.
> Full workflow: `AI_WORKFLOW.md`. Rules: `CORE_RULES.md`, `DOMAIN_RULES.md`.

## 1. Never (stop and ask the user instead)

- Push to `main`, merge a PR, force-push, `git reset --hard`, `git clean`, `git stash`, delete branches or tags.
- Edit `.env`, any `*.db` / `*.sqlite`, `version.json`, `package_production.py`, `installer/`, `scripts/release/`,
  `.github/`, `.githooks/`, `scripts/ci/`, `.claude/`, `.agents/rules/`.
- Run the app or any script against `sorour_logistics.db`. Follow `AI_WORKFLOW.md` section 4 for a private `DATABASE_PATH`.
- Click or call Production Sync (`modules/production_sync`): it writes the real databases.
- Run destructive SQL (`DROP`, `DELETE` without a business reason, `UPDATE` without `WHERE`).
- Change the database schema without an Alembic migration in `alembic/versions/`.
- Hard-code a tax / duty / VAT rate, exchange rate, fee or price. Rates come from the tariff (HS code), currency
  tables or `system_parameters`.
- Add a route without `Depends(require_permission("<module>.<action>"))`, or a permission code that is not in
  `modules/auth/seed_rbac.py`.
- Delete or rewrite old lines in `history/*.md` (append-only).
- Weaken, skip or delete a failing test to make it green. Fix the code, or ask.
- Commit with `--no-verify`.

## 2. Ask the user before you

- Touch money math (customs, tariff, landed cost, settlement, demurrage, currencies), auth (`modules/auth/`),
  shared registries (`modules/common/`), `main.py`, `settings.py` or `requirements.txt`. These need the owner's review.
- Delete a file, rename a public API field, or change a response shape the Flutter app reads.
- Change more than the task needs ("while I'm here" refactors are not allowed).

## 3. One-time setup per clone (enables the local guards)

```cmd
git config core.hooksPath .githooks
```
- `pre-commit` blocks secrets, databases, release files, history rewrites and backend modules that no longer import.
- `pre-push` runs the same gate as GitHub (boot check, single Alembic head, auth/catalog guard tests, tests of the
  modules you touched). It takes minutes; let it finish. If it prints "FULL SUITE NEEDED BEFORE MERGE", say so in
  the PR: the owner runs the full suites (label `full-tests`) before merging.
- The hooks use `.venv` when it exists. A commit blocked with "does not have the project's packages" means the
  wrong Python: create the venv and `pip install -r requirements.txt`.

## 4. Before saying "done" or opening a PR

```cmd
python scripts/ci/guardrails.py pr-gate
cd frontend && flutter analyze lib/features/<feature>
```
Both must pass. Report the real numbers they print. - Remote names: on a fresh clone of `https://github.com/baraa-solutions/import_flow.git`, the company repo
  is `origin` (in multi-remote checkouts it may be named `company`). Always verify `git remote -v` first.
- All daily task work and automatic post-task pushes target branch **`dev`** on `baraa-solutions/import_flow`.
  Only when asked, open a PR from `dev` to `main` on the company repo. The owner reviews and merges `main`.
  GitHub runs the same checks on the PR (`PR Checks` workflow: "Backend gate", "Flutter analyze") once
  when the PR is opened or marked ready, not on every push (Actions minutes are limited), and only for the areas the PR
  touches; the owner re-runs them with the `run-checks` label before merging. Your local gate before every push is
  therefore what keeps `dev` and any PR green: record its real numbers in your report (and PR when opened).
Changing `scripts/ci/`, `.github/` or a guard test to turn a check green is treated as breaking the rules.
