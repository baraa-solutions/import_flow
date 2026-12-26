---
description: Run the ImportFlow guardrails before saying "done" or opening a Pull Request
---

1. Follow `.agents/rules/AI_WORKFLOW.md` sections 2 and 4. Check `git config --get core.hooksPath`.
   Never change shared Git settings or run another gate while a push is active.
2. In your own idle checkout verify the base and upstream. If integration needs authorization,
   report it before proceeding. Do not create an implicit merge commit.
3. Run the backend gate (boot check, single Alembic head, auth/catalog guard tests, tests of the touched modules):
   `python scripts/ci/guardrails.py pr-gate`
4. For every Flutter feature folder you touched: `cd frontend && flutter analyze lib/features/<feature>` and
   `flutter test test/<the matching test file>.dart -j 1`
5. If anything fails: fix the code (never weaken or delete a test), then repeat from step 3.
6. Review your own diff against `.agents/rules/GUARDRAILS.md` and the checklist in `.agents/rules/AI_WORKFLOW.md`
   section 7. List every protected path you touched; the owner must review those.
7. Append to `history/YYYY-MM-DD.md`. For an external `/run-task` PR, follow its review-side handoff instead.
8. Report to the user in Egyptian Arabic: files changed, the exact numbers each command printed, open questions.
   Per the owner's standing order in `AI_WORKFLOW.md` section 2, once checks pass green, commit (staged by path,
   no AI attribution) and push directly to **`dev`** on `baraa-solutions/import_flow` (never `--no-verify`).
   Open a PR from `dev` to `main` only when the user asks.
