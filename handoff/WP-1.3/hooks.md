# Handoff WP-1.3: Integration Hooks & File Handling Audit

## 1. Scope and Ownership
- **Owner**: WP-1.3 (Path Traversal & Safe File Handling)
- **Files Owned & Modified**:
  - `modules/common/safe_paths.py` (New centralized safe path resolution, sanitization, and upload validation)
  - `modules/stage_notes/service.py` (Strict path containment, 403 Forbidden rejection, safe attachment upload & download)
  - `modules/stage_notes/router.py` (Clean router attachment download endpoint)
  - `tests/unit/test_safe_paths.py` (Comprehensive negative & positive path security tests)
  - `tests/unit/test_stage_notes_service.py` (Service integration, traversal tampering negative tests)

## 2. File-Serving Sites Audit Across Codebase
A comprehensive AST and regex scan across all 86 backend modules for `FileResponse`, `StreamingResponse`, `send_file`, and filesystem read/write operations revealed:

1. **`FileResponse` from Filesystem:**
   - **`modules/stage_notes/router.py:101`** (`GET /api/v1/stage-notes/attachments/{id}/download`):
     - **Status**: SECURED.
     - Resolved via `resolve_safe_path(att.file_path, STORAGE_DIR)` with `os.path.commonpath` boundary verification.
     - Any path escaping `STORAGE_DIR` (via traversal `..`, drive letters `C:`, absolute paths `/etc/...`, UNC `\\...`, null bytes, or escaping symlinks) immediately triggers `HTTPException(status_code=403, detail="Access denied: invalid file path.")`.

2. **Temporary File Writes (Other Modules):**
   - **`modules/smart_email_listener/service.py:769-777`**:
     - Writes temporary base64 email attachments to `tempfile.gettempdir()` for Outlook COM dispatch.
     - *Recommendation for Integrator / Email Listener Owner*: Replace `safe_filename = os.path.basename(raw_filename)` with `modules.common.safe_paths.sanitize_filename(raw_filename)` to strip dangerous characters and control characters.
   - **`modules/app_update/service.py`**:
     - Local update staging and process execution; uses `_open_share_deny_write` on trusted update packages.

3. **In-Memory Streaming (Safe from Path Traversal):**
   - `modules/original_documents_collection/router.py`: Streams `io.BytesIO` Excel workbooks via `StreamingResponse`.
   - `modules/cargox/router.py`: Streams dynamic `io.BytesIO` Excel workbooks.
   - `modules/system_observability/router.py`: Generates in-memory ZIP archive bytes.
   - `modules/import_companies/router.py`, `modules/suppliers/router.py`, `modules/projects/router.py`: Stream dynamic templates.

## 3. Shared Helpers Exported
`modules.common.safe_paths` exports:
- `resolve_safe_path(untrusted_path, base_dir) -> Path`
- `sanitize_filename(filename) -> str`
- `validate_upload(filename, content_length, max_size_bytes, allowed_extensions) -> str`
- `ALLOWED_DOCUMENT_EXTENSIONS` (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.xlsx`, `.xls`, `.csv`, `.docx`, `.doc`, `.txt`)
- `MAX_FILE_SIZE_BYTES` (25 MB: `25 * 1024 * 1024`)
