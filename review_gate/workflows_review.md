# CI/CD Workflows Audit & Zero-Tolerance Verification

## Scope of Audit
This audit verifies GitHub Actions workflows (`.github/workflows/*`) against Zero-Tolerance standards, execution ordering, tool integrity, and artifact persistence.

---

## 1. Execution Order: Build vs. Client Gate (`build_and_release.yml`)

### Requirement
Client checks 1, 3, 4, 5, and 7 require compiled release artifacts (executables, DLLs, installer, portable bundle). Running the client gate prior to artifact build causes immediate failure under zero-tolerance rules.

### Verification
In `.github/workflows/build_and_release.yml`:
1. **Line 58**: `Pre-Deploy Verification Gate (Backend Track)` runs prior to compilation, validating backend source code, migrations, tests, transport, and local observability.
2. **Lines 80–118**: The release build pipeline executes sequentially:
   - `build_backend_exe.py` produces `backend.exe`
   - `flutter build windows --release` produces `frontend.exe`
   - `package_production.py --no-bump` stages the portable bundle
   - `ISCC.exe installer/importflow_setup.iss` builds `Sorour_Logistics_Setup_v*.exe`
3. **Lines 136–138**: `Pre-Deploy Verification Gate (Client Track)` executes **AFTER** the installer compilation step.
4. **Conclusion**: Build -> Client Gate ordering is strictly maintained.

---

## 2. Blocking Enforcement (Zero-Tolerance)

### Requirement
No gate step may have `continue-on-error: true` or ignore non-zero exit codes. Any failure must halt deployment.

### Verification
- `.github/workflows/build_and_release.yml`:
  - `Pre-Deploy Verification Gate (Backend Track)`: `continue-on-error` is **absent** (defaults to `false`).
  - `Pre-Deploy Verification Gate (Client Track)`: `continue-on-error` is **absent** (defaults to `false`).
- `.github/workflows/pr_checks.yml`:
  - `Pre-Deploy Verification Gate (Backend Track)`: `continue-on-error` is **absent** (defaults to `false`).
- **Conclusion**: Any gate check failure causes immediate exit with non-zero status code, halting the pipeline.

---

## 3. Tool Integrity: Pinned Gitleaks v8.18.4 with SHA-256 Verification

### Requirement
Tools must be pinned to immutable versions and cryptographically verified. Unpinned package manager installs (e.g., `choco install gitleaks` without version/hash) are forbidden.

### Verification
Both `build_and_release.yml` and `pr_checks.yml` have been updated with cryptographic hash verification:
```powershell
shell: pwsh
run: |
  $version = "8.18.4"
  $expectedSha = "9ba442ca7dda19885a2e569f43a127289feeb2b5fb0dfa251dafd277f4a0ba91"
  $url = "https://github.com/gitleaks/gitleaks/releases/download/v$version/gitleaks_${version}_windows_x64.zip"
  $zipPath = "$env:RUNNER_TEMP\gitleaks.zip"
  $destDir = "$env:RUNNER_TEMP\gitleaks"
  Invoke-WebRequest -Uri $url -OutFile $zipPath
  $actualSha = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLower()
  if ($actualSha -ne $expectedSha) {
    Write-Error "Gitleaks SHA-256 checksum mismatch! Expected $expectedSha but got $actualSha"
    exit 1
  }
  Expand-Archive -Path $zipPath -DestinationPath $destDir -Force
  $destDir | Out-File -FilePath $env:GITHUB_PATH -Append -Encoding utf8
  & "$destDir\gitleaks.exe" version
```
- **Windows x64 Zip Hash**: `9ba442ca7dda19885a2e569f43a127289feeb2b5fb0dfa251dafd277f4a0ba91`
- **Extracted Binary Hash**: `b3ef977b1b8b3f6921e16759e7cfbd91cf738c4f6aa13e676d8e0ed264103912`
- **Linux x64 Tarball Hash**: `ba6dbb656933921c775ee5a2d1c13a91046e7952e9d919f9bac4cec61d628e7d`

---

## 4. Secret Cleanliness in Workflow YAMLs

### Requirement
Workflows must contain zero plaintext credentials, API keys, or embedded secrets.

### Verification
- `build_and_release.yml`: Only uses standard `${{ secrets.GITHUB_TOKEN }}` for GitHub Release publication. Least-privilege permissions applied (`contents: read` job level; `contents: write` restricted solely to release publication).
- `pr_checks.yml`: Zero secrets referenced. Uses read-only `GITHUB_OUTPUT` / `GITHUB_ENV`.
- `full_tests.yml`, `publish_update.yml`, `resign_update_manifest.yml`: Secrets are securely passed via GitHub Environment Secrets (`SECRETS.*`).

---

## 5. Gate Report Upload with `if: always()`

### Requirement
When gate checks fail, CI must preserve the JSON verification report as an uploaded artifact to facilitate root-cause analysis.

### Verification
- `build_and_release.yml`:
  ```yaml
  - name: Upload Gate Verification Reports
    if: always()
    uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2
    with:
      name: pre-deploy-gate-reports
      path: dist/gate-*-report.json
  ```
- `pr_checks.yml`:
  ```yaml
  - name: Upload Gate Verification Report
    if: always()
    uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2
    with:
      name: pre-deploy-gate-backend-pr
      path: dist/gate-backend-pr.json
  ```
- **Conclusion**: Both workflows guarantee report persistence under both pass and fail conditions.

---

## 6. Elimination of Deprecated Gate Environment Variables

### Requirement
`GATE_LIVE_HTTPS_URL` and `SENTRY_DSN` are formally eliminated per Owner Decisions D1 & D2.

### Verification
- A repository-wide regex search (`git grep -E "GATE_LIVE_HTTPS_URL|SENTRY_DSN"`) confirms **zero references** remain in `.github/workflows/*.yml`.
