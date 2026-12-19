# ENV-KEY-FOLLOWUP — 2026-12-18

Owner decision: refuse startup when two configured keys conflict and a unique winner cannot be established. This supersedes the earlier AppData-precedence draft. Neither file should be removed, overwritten or regenerated to silence the error.

| Evidence | Required outcome |
|---|---|
| Same value or a single configured source | Preserve the existing load and migration policy. |
| Exactly one candidate authenticates every protected item | Keep the existing selection logic. |
| No encrypted evidence, unreadable database, neither candidate, split data or ambiguous evidence | Refuse startup; identify the two files and the affected setting without printing key material. |

The refusal now includes recovery advice in both languages for SECRET_KEY and BACKUP_ENCRYPTION_KEY. Retain both files and ask the administrator to verify the pre-upgrade key using an isolated backup before reconciling the configuration. With no evidence, escalate rather than assuming which file was active.

No real environment file, installed application, live database or archived database is needed for the regression cases. The frozen-process fixtures use synthetic files only. Run the focused frozen-path and secret-safety tests in a private environment after the active gate; then verify the installer and bundle checks separately. No merge without the required gate and owner review.
