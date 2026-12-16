---
description: Execute one planned task by id (e.g. /run-task FE03-T02) after checking it exists and is fully specified
---

1. Read `.agents/rules/GUARDRAILS.md`, then `.agents/rules/TASK_INTAKE.md`. Do its Step 0 (sync check: issue #12,
   your PRs with changes requested, rule files on `origin/main`) first, then apply the intake gate to the task id
   (or description) the user gave. If the gate says STOP, report to the user in Egyptian Arabic and end here.
2. Read the task's full section in its report: Files to change, Steps, Acceptance criteria, Tests to add, Out of scope.
3. Open every cited file and confirm the problem still exists. If it is already fixed, report it and end here.
4. Follow `AI_WORKFLOW.md` section 2 to prepare an isolated `fix/<task-id-lowercase>` branch.
5. Change only the files the task lists. Note any unrelated problem in your final message and leave it unfixed.
6. Add the specified tests. Apply `.agents/workflows/pre-pr-check.md` and record the exact counts.
7. Keep `TASKS.md` status rows and shared history out of the external task PR. The review side owns
   the append-only entry after merge. Supply the proposed entry with the handoff.
8. Commit, push and open a PR only when explicitly requested for the respective action.
   Use Conventional Commits in English without AI attribution. Never merge the PR.
9. Report in Egyptian Arabic with changed files, test counts and outstanding checks.
