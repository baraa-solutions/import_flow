r"""
ImportFlow ERP — Path Traversal Prevention and Safe File Handling
================================================================
Provides strict containment and validation for filesystem paths, safe filename
sanitization, and file upload verification against traversal, UNC, and symlink attacks.
"""

import os
import re
import urllib.parse
from pathlib import Path
from typing import Optional, Set, Union


# Common allowlist for business documents and attachments
ALLOWED_DOCUMENT_EXTENSIONS: Set[str] = {
    ".pdf", ".png", ".jpg", ".jpeg", ".webp",
    ".xlsx", ".xls", ".csv",
    ".docx", ".doc", ".txt",
}
DEFAULT_ALLOWED_EXTENSIONS = ALLOWED_DOCUMENT_EXTENSIONS

MAX_FILE_SIZE_BYTES: int = 25 * 1024 * 1024  # 25 MB
DEFAULT_MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_BYTES


def sanitize_filename(filename: Optional[str]) -> str:
    r"""
    Sanitize an untrusted filename to prevent directory traversal and injection.
    - Strips directory path components (both UNIX / and Windows \)
    - Decodes URL-encoded characters and re-checks
    - Strips null bytes and control characters
    - Removes leading/trailing spaces and dots
    - Replaces forbidden filesystem characters
    """
    if not filename:
        return "unnamed_file"

    # Decode any URL-encoded sequences
    decoded = urllib.parse.unquote(filename)

    # Check for null bytes
    if "\x00" in decoded:
        raise ValueError("Filename contains forbidden null byte")

    # Strip directory separators
    base = os.path.basename(decoded.replace("\\", "/"))

    # Remove illegal characters for Windows and POSIX: < > : " / \ | ? *
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', base)

    # Strip leading/trailing dots and spaces
    cleaned = cleaned.strip(". ")

    if not cleaned:
        return "sanitized_file"

    return cleaned


def resolve_safe_path(untrusted_path: Union[str, Path], base_dir: Union[str, Path]) -> Path:
    """
    Resolves `untrusted_path` against `base_dir` and verifies strict containment.
    Rejects:
    - Null bytes (\x00)
    - UNC network paths (\\\\server\\share or //server/share)
    - Absolute or drive-letter paths (e.g. C:\\..., /etc/...)
    - Directory traversal sequences (../, ..\\)
    - Symlinks escaping the allowed base directory

    Returns the canonical resolved Path strictly inside base_dir.
    Raises ValueError on any violation.
    """
    if not untrusted_path:
        raise ValueError("Path cannot be empty")

    path_str = str(untrusted_path).strip()

    # 1. Null byte check
    if "\x00" in path_str:
        raise ValueError("Path contains forbidden null byte")

    # 2. Reject UNC paths
    if path_str.startswith(("\\\\", "//")):
        raise ValueError("UNC network paths are forbidden")

    # 3. Reject absolute or drive-letter paths (POSIX and Windows)
    if path_str.startswith(("/", "\\")) or os.path.isabs(path_str) or re.match(r'^[a-zA-Z]:', path_str):
        raise ValueError("Absolute and drive-letter paths are forbidden")

    # 4. Check for URL-encoded traversal variants
    decoded = urllib.parse.unquote(path_str)
    if "\x00" in decoded:
        raise ValueError("Path contains forbidden null byte")
    if decoded.startswith(("\\\\", "//")):
        raise ValueError("UNC network paths are forbidden")
    if decoded.startswith(("/", "\\")) or os.path.isabs(decoded) or re.match(r'^[a-zA-Z]:', decoded):
        raise ValueError("Absolute and drive-letter paths are forbidden")
    if ".." in decoded.replace("\\", "/").split("/"):
        raise ValueError("Directory traversal sequence '..' detected")

    resolved_base = Path(base_dir).resolve()
    target_candidate = (resolved_base / path_str).resolve()

    # 5. Strict commonpath containment verification
    try:
        common = os.path.commonpath([str(resolved_base), str(target_candidate)])
    except ValueError as exc:
        raise ValueError(f"Cross-drive or invalid path: {exc}") from exc

    if common != str(resolved_base):
        raise ValueError(f"Path traversal detected: target '{target_candidate}' escapes base '{resolved_base}'")

    # 6. Target must not be the base directory itself when resolving a file
    if target_candidate == resolved_base:
        raise ValueError("Target path resolves to the base directory itself")

    # 7. Symlink escape check: realpath must also be contained
    real_target = Path(os.path.realpath(str(target_candidate)))
    real_base = Path(os.path.realpath(str(resolved_base)))
    if os.path.commonpath([str(real_base), str(real_target)]) != str(real_base):
        raise ValueError("Symlink escapes the allowed base directory")

    return target_candidate


def validate_upload(
    filename: Optional[str],
    content_length: Optional[int] = None,
    max_size_bytes: int = MAX_FILE_SIZE_BYTES,
    allowed_extensions: Optional[Set[str]] = None,
) -> str:
    """
    Validates uploaded file parameters: extension and size.
    Returns the normalized extension.
    Raises ValueError on validation failure.
    """
    if not filename:
        raise ValueError("Uploaded file must have a filename")

    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name.lower())

    allowlist = allowed_extensions or ALLOWED_DOCUMENT_EXTENSIONS
    if ext not in allowlist:
        raise ValueError(f"File extension '{ext}' is not permitted. Allowed: {sorted(allowlist)}")

    if content_length is not None and content_length > max_size_bytes:
        raise ValueError(f"File size {content_length} bytes exceeds maximum limit of {max_size_bytes} bytes")

    return ext
