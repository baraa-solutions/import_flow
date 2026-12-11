# Branch Audit, Merge & Archive Status — 2026-12-11

## Summary

- Baseline `main` before this pass: `dee8b93481f9054db01013371729cbf98bc4ca53`.
- `docs/local-plans-and-perf-helper` merged into `main` at `64324e35d3e5ecdc27d02e249cf9b6f05bab1ed2`.
- 64 branch refs were inventoried (local and `origin`, including remote `main` and the symbolic `origin` ref).
- 60 remote branches were archived with `archive/*` tags and deleted from GitHub.
- The only remaining remote branch is `main` (plus the symbolic `origin`/`origin/HEAD` ref).
- Three old unmerged-topology branches (CIF tests, Incoterm v1, release v2.6.0) were archived and deleted rather than merged because their content is superseded.
- The final push to `main` was performed without running the test suite, per the owner's explicit instruction.

## Complete Inventory

| Scope | Branch | Tip | Merged before cleanup | Ahead | Behind | Final status / action |
|---|---|---|---|---:|---:|---|
| local | `docs/local-plans-and-perf-helper` | `b07608b503` | No | 1 | 41 | Merged at `64324e35d3`; archived as `archive/docs/local-plans-and-perf-helper`; local branch deleted |
| local | `fix/step-config-table-scrollable` | `52cbb98a96` | Yes | 0 | 40 | Merged; archived as `archive/fix/step-config-table-scrollable`; local branch retained because it is checked out in F:/Sorour_Logistics |
| remote | `origin` | `dee8b93481` | Yes | 0 | 0 | Symbolic remote ref pointing to main; retained |
| remote | `origin/chore/b1-shared-codes-and-params` | `c14a8c6469` | Yes | 0 | 159 | Already merged; archived as `archive/chore/b1-shared-codes-and-params`; remote branch deleted |
| remote | `origin/ci/gate-head-agnostic` | `cfcf4052ed` | Yes | 0 | 124 | Already merged; archived as `archive/ci/gate-head-agnostic`; remote branch deleted |
| remote | `origin/ci/guard-tests-async-codes` | `aa93695239` | Yes | 0 | 127 | Already merged; archived as `archive/ci/guard-tests-async-codes`; remote branch deleted |
| remote | `origin/ci/shard-backend-gate` | `e3bfb9dfdf` | Yes | 0 | 130 | Already merged; archived as `archive/ci/shard-backend-gate`; remote branch deleted |
| remote | `origin/docs/local-plans-and-perf-helper` | `b07608b503` | No | 1 | 41 | Merged into main; archived and remote branch deleted |
| remote | `origin/feat/b2-l1-auth-ws-hardening` | `32c01aa7e8` | Yes | 0 | 158 | Already merged; archived as `archive/feat/b2-l1-auth-ws-hardening`; remote branch deleted |
| remote | `origin/feat/b2-l2-four-eyes-approval` | `157a9f30f9` | Yes | 0 | 159 | Already merged; archived as `archive/feat/b2-l2-four-eyes-approval`; remote branch deleted |
| remote | `origin/feat/b2-l3-clearance-tariff-guards` | `e6b4dcc89d` | Yes | 0 | 158 | Already merged; archived as `archive/feat/b2-l3-clearance-tariff-guards`; remote branch deleted |
| remote | `origin/feat/b2-l5-integrations-crypto-llm-gate` | `e301066f73` | Yes | 0 | 156 | Already merged; archived as `archive/feat/b2-l5-integrations-crypto-llm-gate`; remote branch deleted |
| remote | `origin/feat/c2-t31-optimistic-locking-v2` | `eee56dc747` | Yes | 0 | 97 | Already merged; archived as `archive/feat/c2-t31-optimistic-locking-v2`; remote branch deleted |
| remote | `origin/feat/c2-t31-optimistic-locking-v3` | `a0e4b9afc3` | Yes | 0 | 94 | Already merged; archived as `archive/feat/c2-t31-optimistic-locking-v3`; remote branch deleted |
| remote | `origin/feat/c2-t31-optimistic-locking-v4` | `120558ff40` | Yes | 0 | 92 | Already merged; archived as `archive/feat/c2-t31-optimistic-locking-v4`; remote branch deleted |
| remote | `origin/feat/c2-t31-write-tx-503-v1` | `d5e94d732b` | Yes | 0 | 40 | Already merged; archived as `archive/feat/c2-t31-write-tx-503-v1`; remote branch deleted |
| remote | `origin/feat/cif-frontend-align-v1` | `fb520511ae` | Yes | 0 | 97 | Already merged; archived as `archive/feat/cif-frontend-align-v1`; remote branch deleted |
| remote | `origin/feat/cif-xfail-tests-v1` | `68683598d5` | No | 1 | 100 | Superseded by newer CIF tests on main; archived and deleted remotely (not merged) |
| remote | `origin/feat/conf04-cif-track3` | `bd6cff597b` | Yes | 0 | 125 | Already merged; archived as `archive/feat/conf04-cif-track3`; remote branch deleted |
| remote | `origin/feat/d1-insurance-v1` | `16ed103cf0` | Yes | 0 | 101 | Already merged; archived as `archive/feat/d1-insurance-v1`; remote branch deleted |
| remote | `origin/feat/d1-insurance-v2` | `6855b1d29a` | Yes | 0 | 100 | Already merged; archived as `archive/feat/d1-insurance-v2`; remote branch deleted |
| remote | `origin/feat/d2-demurrage-radar-cbm` | `c5ff9d9849` | Yes | 0 | 159 | Already merged; archived as `archive/feat/d2-demurrage-radar-cbm`; remote branch deleted |
| remote | `origin/feat/d3-tariff-eu-v1` | `708a8754c0` | Yes | 0 | 121 | Already merged; archived as `archive/feat/d3-tariff-eu-v1`; remote branch deleted |
| remote | `origin/feat/d4-eur1-unlocode` | `5fc0eecd39` | Yes | 0 | 159 | Already merged; archived as `archive/feat/d4-eur1-unlocode`; remote branch deleted |
| remote | `origin/feat/d4-remaining-v1` | `e84466ac7a` | Yes | 0 | 121 | Already merged; archived as `archive/feat/d4-remaining-v1`; remote branch deleted |
| remote | `origin/feat/e1-screens-80-83-v1` | `8a57153792` | Yes | 0 | 121 | Already merged; archived as `archive/feat/e1-screens-80-83-v1`; remote branch deleted |
| remote | `origin/feat/e1-screens-80-83-v2` | `b10d80ea5a` | Yes | 0 | 120 | Already merged; archived as `archive/feat/e1-screens-80-83-v2`; remote branch deleted |
| remote | `origin/feat/e2-screens-84-87-v1` | `8e00ad7246` | Yes | 0 | 121 | Already merged; archived as `archive/feat/e2-screens-84-87-v1`; remote branch deleted |
| remote | `origin/feat/e2-screens-84-87-v2` | `720dcf546a` | Yes | 0 | 120 | Already merged; archived as `archive/feat/e2-screens-84-87-v2`; remote branch deleted |
| remote | `origin/feat/e3-t51-dialogs-v1` | `8e2dd5b0be` | Yes | 0 | 121 | Already merged; archived as `archive/feat/e3-t51-dialogs-v1`; remote branch deleted |
| remote | `origin/feat/e3-t51-dialogs-v2` | `59b0d163de` | Yes | 0 | 120 | Already merged; archived as `archive/feat/e3-t51-dialogs-v2`; remote branch deleted |
| remote | `origin/feat/e4-t1-cargox-customs-v1` | `b5204d7eda` | Yes | 0 | 40 | Already merged; archived as `archive/feat/e4-t1-cargox-customs-v1`; remote branch deleted |
| remote | `origin/feat/e4-t2-finance-consultation-v1` | `b94c381190` | Yes | 0 | 40 | Already merged; archived as `archive/feat/e4-t2-finance-consultation-v1`; remote branch deleted |
| remote | `origin/feat/g2-ws-permission-revocation` | `42da3b5f06` | Yes | 0 | 104 | Already merged; archived as `archive/feat/g2-ws-permission-revocation`; remote branch deleted |
| remote | `origin/feat/l5-backup-guard-v1` | `42fdae6369` | Yes | 0 | 101 | Already merged; archived as `archive/feat/l5-backup-guard-v1`; remote branch deleted |
| remote | `origin/feat/shared-s1-currency-param-v1` | `109a32e71e` | Yes | 0 | 56 | Already merged; archived as `archive/feat/shared-s1-currency-param-v1`; remote branch deleted |
| remote | `origin/feat/shared-s2-l10n-e1-e2-v1` | `a995a3f723` | Yes | 0 | 55 | Already merged; archived as `archive/feat/shared-s2-l10n-e1-e2-v1`; remote branch deleted |
| remote | `origin/feat/shared-s3-core-dialogs-v1` | `f1544e28d5` | Yes | 0 | 56 | Already merged; archived as `archive/feat/shared-s3-core-dialogs-v1`; remote branch deleted |
| remote | `origin/feat/ttl-90-min` | `e9c912b98a` | Yes | 0 | 119 | Already merged; archived as `archive/feat/ttl-90-min`; remote branch deleted |
| remote | `origin/feat/ttl-docstring-v1` | `ac770b27fd` | Yes | 0 | 102 | Already merged; archived as `archive/feat/ttl-docstring-v1`; remote branch deleted |
| remote | `origin/fix/A-incoterm-insurance-v2` | `ec574afd0c` | Yes | 0 | 55 | Already merged; archived as `archive/fix/A-incoterm-insurance-v2`; remote branch deleted |
| remote | `origin/fix/cargo-insurance-uninsured-fx-v1` | `8c67e18bdd` | Yes | 0 | 97 | Already merged; archived as `archive/fix/cargo-insurance-uninsured-fx-v1`; remote branch deleted |
| remote | `origin/fix/cif-deviations-v1` | `66d358b10f` | Yes | 0 | 98 | Already merged; archived as `archive/fix/cif-deviations-v1`; remote branch deleted |
| remote | `origin/fix/cif-frontend-no-local-calc-v1` | `ea2a47ff52` | Yes | 0 | 55 | Already merged; archived as `archive/fix/cif-frontend-no-local-calc-v1`; remote branch deleted |
| remote | `origin/fix/cif-s6-s8-v1` | `4bd5eb7203` | Yes | 0 | 97 | Already merged; archived as `archive/fix/cif-s6-s8-v1`; remote branch deleted |
| remote | `origin/fix/cockpit-pillars-test-v1` | `517ad3f5dd` | Yes | 0 | 122 | Already merged; archived as `archive/fix/cockpit-pillars-test-v1`; remote branch deleted |
| remote | `origin/fix/gate-respect-database-path-v2` | `75701859dc` | Yes | 0 | 56 | Already merged; archived as `archive/fix/gate-respect-database-path-v2`; remote branch deleted |
| remote | `origin/fix/incoterm-insurance-v1` | `16b532ffa7` | No | 1 | 57 | Superseded by A-incoterm-insurance-v2 on main; archived and deleted remotely (not merged) |
| remote | `origin/fix/main-3-failing-tests` | `45ec744921` | Yes | 0 | 134 | Already merged; archived as `archive/fix/main-3-failing-tests`; remote branch deleted |
| remote | `origin/fix/od06-remove-fake-goeic-defaults` | `a4ef71db83` | Yes | 0 | 125 | Already merged; archived as `archive/fix/od06-remove-fake-goeic-defaults`; remote branch deleted |
| remote | `origin/fix/p0-backend-ci-failures` | `1e0844b014` | Yes | 0 | 159 | Already merged; archived as `archive/fix/p0-backend-ci-failures`; remote branch deleted |
| remote | `origin/fix/p0-flutter-ci-failure` | `dacd8c69f6` | Yes | 0 | 159 | Already merged; archived as `archive/fix/p0-flutter-ci-failure`; remote branch deleted |
| remote | `origin/fix/pin-opentelemetry-v1` | `62bd876b58` | Yes | 0 | 122 | Already merged; archived as `archive/fix/pin-opentelemetry-v1`; remote branch deleted |
| remote | `origin/fix/step-config-table-scrollable` | `52cbb98a96` | Yes | 0 | 40 | Already merged; archived as `archive/fix/step-config-table-scrollable`; remote branch deleted |
| remote | `origin/fix/system-param-deemed-bounds-v1` | `afb9c85794` | Yes | 0 | 97 | Already merged; archived as `archive/fix/system-param-deemed-bounds-v1`; remote branch deleted |
| remote | `origin/fix/t02-acid-execution-days-test` | `b53b316ec0` | Yes | 0 | 159 | Already merged; archived as `archive/fix/t02-acid-execution-days-test`; remote branch deleted |
| remote | `origin/fix/test-clock-flakes-v1` | `6bfe4822ec` | Yes | 0 | 102 | Already merged; archived as `archive/fix/test-clock-flakes-v1`; remote branch deleted |
| remote | `origin/fix/ws-reverify-test-flake-v1` | `ae62879757` | Yes | 0 | 102 | Already merged; archived as `archive/fix/ws-reverify-test-flake-v1`; remote branch deleted |
| remote | `origin/integration/2026-12-02` | `d251ac964a` | Yes | 0 | 103 | Already merged; archived as `archive/integration/2026-12-02-d251ac96`; remote branch deleted |
| remote | `origin/integration/2026-12-05-rc` | `50e82a23f3` | Yes | 0 | 57 | Already merged; archived as `archive/integration/2026-12-05-rc`; remote branch deleted |
| remote | `origin/integration/2026-12-07-rc-w1` | `0a6809af6b` | Yes | 0 | 42 | Already merged; archived as `archive/integration/2026-12-07-rc-w1`; remote branch deleted |
| remote | `origin/main` | `dee8b93481` | Yes | 0 | 0 | Canonical remote main; updated by the final push |
| remote | `origin/release/v2.6.0` | `c836b5eaea` | No | 3 | 322 | Obsolete v2.6.0 assembly; main is v2.7.0 and tag v2.6.0 exists; archived and deleted remotely (not merged) |
| remote | `origin/test/b2-l4-financial-audit-verify` | `5596f313a4` | Yes | 0 | 159 | Already merged; archived as `archive/test/b2-l4-financial-audit-verify`; remote branch deleted |

## Local Branch `main`

- Canonical branch. Docs merge commit: `64324e35d3e5ecdc27d02e249cf9b6f05bab1ed2`.
- This status report commit is the final commit pushed to `origin/main` in this pass.
