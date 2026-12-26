---
description: Execute one planned task by id (e.g. /run-task FE03-T02) after checking it exists and is fully specified
---

1. Read `.agents/rules/GUARDRAILS.md`, then `.agents/rules/TASK_INTAKE.md`. Do its Step 0 (sync check: issue #12,
   your PRs with changes requested, rule files on `origin/main`) first, then apply the intake gate to the task id
   (or description) the user gave. If the gate says STOP, report to the user in Egyptian Arabic and end here.
2. Read the task's full section in its report: Files to change, Steps, Acceptance criteria, Tests to add, Out of scope.
3. Open every cited file and confirm the problem still exists. If it is already fixed, report it and end here.
4. Follow `AI_WORKFLOW.md` section 2 to sync with the latest **`dev`** branch on `baraa-solutions/import_flow`
   (do not leave completed tasks on a separate side branch).
5. Change only the files the task lists. Note any unrelated problem in your final message and leave it unfixed.
6. Add the specified tests. Apply `.agents/workflows/pre-pr-check.md` and record the exact counts.
7. Keep `TASKS.md` status rows and shared history out of the external task PR. The review side owns
   the append-only entry after merge. Supply the proposed entry with the handoff.
8. Once the tests and `pre-pr-check.md` pass green, commit (staged by path, Conventional Commits in English,
   no AI attribution) and **push directly to `dev`** (`git push <remote> HEAD:dev`, never `--no-verify`).
   Open or merge a PR to `main` only when the owner explicitly requests it.
9. Report in Egyptian Arabic with changed files, test counts and outstanding checks.
