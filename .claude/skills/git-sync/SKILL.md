---
name: git-sync
description: Inspect divergence and fast-forward a clean, idle task branch from origin/main on request. Preserve uncommitted work and report conflicts or concurrent sessions before integration.
disable-model-invocation: true
---

# Git Sync

Bring the current branch up to date with `origin/main` using plain `git` (no gh CLI or connector).

## Steps

1. Apply `.agents/rules/AI_WORKFLOW.md` section 2. Inspect the assigned checkout, branch,
   worktrees and local changes before contacting the remote. If another session is active here,
   stay read-only and report the last known state.
2. In an idle checkout you own, verify the intended upstream, then run `git fetch origin`,
   `git rev-list --left-right --count origin/main...HEAD` (behind, ahead) and
   `git log --oneline HEAD..origin/main`. If behind is zero, report the result and stop.
3. Preserve uncommitted work. Never use stash, discard changes or make a WIP commit automatically.
   If dirty, report the affected paths and defer integration. For a clean branch with no local-only
   commits run `git merge --ff-only origin/main`. For divergence, show both sides and obtain
   authorization before any merge commit or rebase. Never rewrite pushed history.
4. In an authorized merge preserve all distinct history entries once, in order. Never overwrite
   protected files or choose a side automatically. Report unresolved conflicts.
5. Verify affected areas per `AI_WORKFLOW.md` sections 4–7. Report the base, changes, checks and
   final divergence in Egyptian Arabic. A sync does not authorize a push or a release.
