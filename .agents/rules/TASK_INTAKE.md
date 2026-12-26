# Task intake gate (Antigravity and any external AI agent)

Apply this gate before coding external contributor work and planned review tasks (`/run-task`).
Direct owner maintenance outside these queues follows `AGENTS.md` and `AI_WORKFLOW.md`.
All tasks remain subject to the protected paths and approvals in `GUARDRAILS.md`.
It sits after `.agents/rules/GUARDRAILS.md` (when present) and before `AI_WORKFLOW.md`.

## Where tasks live

| Area | Checklist | Detailed spec |
|---|---|---|
| Frontend (`FE01..FE10`, `FEX`) | `docs/plans/frontend-review/TASKS.md` | linked report section in `docs/plans/frontend-review/*.md` |
| Backend / accounting (`BE..`, `BEX`, `ACC1..ACC3`) | `docs/plans/backend-review/TASKS.md` | linked report section in `docs/plans/backend-review/*.md` |

## Step 0: sync check (every task, before Step 1)

First follow the session isolation checks in `AI_WORKFLOW.md` section 2. Never sync a checkout used by another session.
The review side posts merges, merge commits pushed to your branches, rule changes and answers on GitHub
(issue #12 and your PRs). Rule files change on `main`. Check both before starting any task:

```
gh issue view 12 --repo ahmedsalahsorour88/Sorour_Logistics --comments
gh search prs --repo ahmedsalahsorour88/Sorour_Logistics --author @me --review changes_requested --state open
git fetch origin
git diff --stat HEAD origin/main -- AGENTS.md .agents/ .antigravityrules .claude/ docs/plans/
```

- Unread instruction, a "changes requested" review, or a merge commit on one of your branches: handle it first,
  and sync only your own clean task branch under the Git workflow.
- Rule files changed: inspect the fetched `origin/main`, re-read `AGENTS.md`, `GUARDRAILS.md`, this file and the changed files.
- Then work directly on the latest **`dev`** branch of `baraa-solutions/import_flow` (per the owner's standing order
  in `AI_WORKFLOW.md` section 2: commit and push completed green tasks directly to `dev`, not to separate side branches).
  First note in your report: `Sync check done at <time>: issue #12 read, rules at <remote>/dev <short hash>`.

## Step 1: find the task

- If the user gives a **task id** (e.g. `FE03-T02`), search both `TASKS.md` files and the report files for that exact id.
- If the user describes work **in free text**, search both `TASKS.md` files and the reports for a task that covers it
  (same screen / module / problem). Show the user the matching id(s) and confirm which one before starting.

## Step 2: check that the task is explained

A task counts as **explained** only if its report section has all of these:

1. Title and Severity
2. Files to change (exact paths)
3. Steps
4. Acceptance criteria
5. Tests to add
6. Depends on (may be "none")

## Step 3: decide

| Situation | What you do |
|---|---|
| Task found, fully explained, every dependency is `done`, not marked review-required | Start, following `AI_WORKFLOW.md` and `.agents/workflows/run-task.md`. |
| Task **not found** in any `TASKS.md` / report | **STOP. Write no code.** Tell the user (in Egyptian Arabic) "التاسك دي مش موجودة في الخطة". Offer a draft spec in the format above. Add it only after the user says yes, appended to the right `TASKS.md` with status `proposed`. A `proposed` task is not executed until the owner changes it to `todo`. |
| Task found but **not fully explained** (any item of Step 2 missing or vague) | **STOP. Write no code.** List exactly which items are missing and ask the user to complete them, or propose the missing parts for approval. |
| A dependency is not `done` | **STOP.** Name the dependency and its status. |
| Marked `review required` / `needs senior review` (migration, money math, auth, permissions) | **STOP.** Tell the user it needs the senior team, not an external agent. |
| Code already fixed (the problem no longer exists at the cited `file:line`) | **STOP.** Report it with evidence and suggest marking the task `done (already fixed)`. |

## Never

- Never invent a task, widen its scope, or merge two tasks without the user's approval.
- Never change a task's Steps or Acceptance criteria to make your work pass.
- Never set a task to `done` unless every acceptance criterion is met and the tests were run with real numbers.
