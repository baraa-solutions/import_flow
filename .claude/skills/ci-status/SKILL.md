---
name: ci-status
description: Show the GitHub Actions CI status for this repository (recent runs, which job and step failed, last green run) using available run data or the public GitHub API. Use when asked whether CI is green, why a build failed, or before merging or releasing.
---

# CI Status

Use the connected checks or CI logs for the requested PR or commit when available.
For publicly readable Actions data the local fallback is:

```bash
python .claude/skills/ci-status/ci_status.py              # last 10 runs on main
python .claude/skills/ci-status/ci_status.py --branch <b> # another branch
```

The script prints each run (time, result, commit, title), and for a failed latest run
the failing job and step, plus the last green run in the window.

## Interpreting results

- Match the requested branch, commit and workflow. A successful unrelated run says nothing
  about the requested checks. Distinguish pending, failed, cancelled and unavailable results.
- Check `.github/workflows/` for current triggers. `pr_checks.yml` and `full_tests.yml` handle PR
  checks. `build_and_release.yml` handles version tags or manual dispatch. Publication and
  manifest re-signing use separate workflows.
- An inaccessible API, missing remote or empty result does not establish a pass or failure.
  Report the limitation without printing remote URLs or credentials. Never trigger a new run
  as part of a status lookup.
- For authorized local reproduction follow `.agents/rules/AI_WORKFLOW.md` sections 2, 4 and 5.
  Report the run link, SHA, failed step and supporting evidence in Egyptian Arabic.
