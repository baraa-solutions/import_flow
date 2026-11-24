"""
Unit Tests for WP-1.3: Safe Paths and Path Traversal Prevention
tests/unit/test_safe_paths.py
"""

import os
from pathlib import Path
import pytest
from fastapi import HTTPException

from modules.common.safe_paths import (
    resolve_inside,
    resolve_safe_path,
    sanitize_filename,
    validate_upload,
)
from modules.stage_notes.service import _resolve_attachment_path, STORAGE_DIR


@pytest.fixture
def temp_base_dir(tmp_path):
    base = tmp_path / "storage"
    base.mkdir(parents=True, exist_ok=True)
    return base


# Negative tests first!
def test_path_traversal_parent_dir_rejected(temp_base_dir):
    """Negative: ../ traversal rejected."""
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected|escapes"):
        resolve_safe_path("../secret.txt", temp_base_dir)

    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected|escapes"):
        resolve_safe_path("sub/../../secret.txt", temp_base_dir)


def test_path_traversal_windows_backslash_rejected(temp_base_dir):
    """Negative: ..\\ traversal rejected."""
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected|escapes"):
        resolve_safe_path("..\\windows\\system32", temp_base_dir)


def test_path_traversal_absolute_path_rejected(temp_base_dir):
    """Negative: Absolute path outside base rejected."""
    with pytest.raises(ValueError, match="Absolute and drive-letter paths are forbidden|escapes base|Cross-drive|Path traversal detected"):
        resolve_safe_path("/etc/passwd", temp_base_dir)


def test_path_traversal_drive_letter_rejected(temp_base_dir):
    """Negative: Windows drive letter path outside base rejected."""
    with pytest.raises(ValueError, match="Absolute and drive-letter paths are forbidden|escapes base|Cross-drive|Path traversal detected"):
        resolve_safe_path("C:\\Windows\\System32\\cmd.exe", temp_base_dir)

    with pytest.raises(ValueError, match="Absolute and drive-letter paths are forbidden|escapes base|Cross-drive|Path traversal detected"):
        resolve_safe_path("D:config.ini", temp_base_dir)


def test_path_traversal_null_byte_rejected(temp_base_dir):
    """Negative: Null byte rejected."""
    with pytest.raises(ValueError, match="null byte"):
        resolve_safe_path("valid.txt\x00.exe", temp_base_dir)


def test_path_traversal_unc_path_rejected(temp_base_dir):
    """Negative: UNC path rejected."""
    with pytest.raises(ValueError, match="UNC network paths are forbidden"):
        resolve_safe_path("\\\\192.168.1.1\\share\\file.txt", temp_base_dir)

    with pytest.raises(ValueError, match="UNC network paths are forbidden"):
        resolve_safe_path("//server/share/file.txt", temp_base_dir)


def test_path_traversal_url_encoded_variants_rejected(temp_base_dir):
    """Negative: URL-encoded traversal variants (%2e%2e%2f) rejected."""
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected"):
        resolve_safe_path("%2e%2e%2fsecret.txt", temp_base_dir)

    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected"):
        resolve_safe_path("%2e%2e%5csecret.txt", temp_base_dir)


def test_path_traversal_symlink_escape_rejected(temp_base_dir, tmp_path, monkeypatch):
    """Negative: Symlink pointing outside base directory rejected."""
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("sensitive data", encoding="utf-8")

    link_path = temp_base_dir / "symlink_escape.txt"
    try:
        os.symlink(outside_file, link_path)
    except (OSError, NotImplementedError):
        # On environments lacking symlink creation privileges, test logic hermetically via realpath
        link_path.write_text("stub", encoding="utf-8")
        orig_realpath = os.path.realpath
        monkeypatch.setattr(
            os.path,
            "realpath",
            lambda p, *a, **kw: str(outside_file.resolve()) if str(link_path) in str(p) else orig_realpath(p, *a, **kw),
        )

    with pytest.raises(ValueError, match="Symlink escapes|escapes base"):
        resolve_safe_path("symlink_escape.txt", temp_base_dir)


# Positive tests
def test_valid_safe_file_passes(temp_base_dir):
    """Positive: Clean file path within base directory resolves correctly."""
    valid_file = temp_base_dir / "invoice_123.pdf"
    valid_file.write_text("dummy", encoding="utf-8")

    resolved = resolve_safe_path("invoice_123.pdf", temp_base_dir)
    assert resolved == valid_file.resolve()


def test_sanitize_filename():
    """Sanitize filename strips path components, illegal characters, and null bytes."""
    assert sanitize_filename("..\\..\\malicious.pdf") == "malicious.pdf"
    assert sanitize_filename("/var/log/app.log") == "app.log"
    assert sanitize_filename("safe_file_123.pdf") == "safe_file_123.pdf"

    with pytest.raises(ValueError, match="null byte"):
        sanitize_filename("bad\x00file.png")


def test_validate_upload():
    """Validate upload checks extensions and size limits."""
    ext = validate_upload("document.pdf", content_length=1000)
    assert ext == ".pdf"

    with pytest.raises(ValueError, match="not permitted"):
        validate_upload("script.sh")

    with pytest.raises(ValueError, match="exceeds maximum limit"):
        validate_upload("huge.pdf", content_length=100 * 1024 * 1024)

    with pytest.raises(ValueError, match="exceeds maximum limit"):
        validate_upload("oversize.pdf", content_length=26 * 1024 * 1024)


def test_stage_notes_resolve_attachment_path_blocks_traversal():
    """Stage notes path resolver raises HTTP 403 or 400 when given traversal paths."""
    with pytest.raises(HTTPException) as exc_info:
        _resolve_attachment_path("../../etc/passwd")
    assert exc_info.value.status_code in (400, 403)
    assert "invalid file path" in exc_info.value.detail.lower()

    with pytest.raises(HTTPException) as exc_info:
        _resolve_attachment_path("C:\\Windows\\win.ini")
    assert exc_info.value.status_code in (400, 403)
    assert "invalid file path" in exc_info.value.detail.lower()

    with pytest.raises(HTTPException) as exc_info:
        _resolve_attachment_path("..\\..\\secret.db")
    assert exc_info.value.status_code in (400, 403)
    assert "invalid file path" in exc_info.value.detail.lower()


def test_resolve_inside_negative_variants(temp_base_dir):
    """Negative tests first for resolve_inside contract."""
    # ../x
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected|escapes"):
        resolve_inside(temp_base_dir, "../x")

    # ..\x
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected|escapes"):
        resolve_inside(temp_base_dir, "..\\x")

    # absolute path outside
    with pytest.raises(ValueError, match="Path traversal detected|escapes base|Cross-drive"):
        resolve_inside(temp_base_dir, "C:\\Windows\\win.ini")

    with pytest.raises(ValueError, match="Path traversal detected|escapes base|Cross-drive"):
        resolve_inside(temp_base_dir, "/etc/passwd")

    # UNC path
    with pytest.raises(ValueError, match="UNC network paths are forbidden"):
        resolve_inside(temp_base_dir, "\\\\server\\share\\evil.pdf")

    # URL-encoded variants
    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected"):
        resolve_inside(temp_base_dir, "%2e%2e/x")

    with pytest.raises(ValueError, match="Directory traversal sequence '..' detected"):
        resolve_inside(temp_base_dir, "%2e%2e\\x")

    # Null byte
    with pytest.raises(ValueError, match="null byte"):
        resolve_inside(temp_base_dir, "safe.pdf\x00.exe")


def test_resolve_inside_symlink_escape(temp_base_dir, tmp_path, monkeypatch):
    """Negative: Symlink escape rejected by resolve_inside."""
    target_file = tmp_path / "sensitive.txt"
    target_file.write_text("secret", encoding="utf-8")
    symlink_file = temp_base_dir / "symlink_test.txt"
    try:
        os.symlink(target_file, symlink_file)
    except (OSError, NotImplementedError):
        # On environments lacking symlink creation privileges, test logic hermetically via realpath
        symlink_file.write_text("stub", encoding="utf-8")
        orig_realpath = os.path.realpath
        monkeypatch.setattr(
            os.path,
            "realpath",
            lambda p, *a, **kw: str(target_file.resolve()) if str(symlink_file) in str(p) else orig_realpath(p, *a, **kw),
        )

    with pytest.raises(ValueError, match="Symlink escapes|escapes base"):
        resolve_inside(temp_base_dir, "symlink_test.txt")


def test_symlink_escape_detection_cannot_be_bypassed(temp_base_dir, tmp_path, monkeypatch):
    """Hermetic: verify symlink escape check strictly raises ValueError when realpath escapes."""
    escaping_target = tmp_path / "escaped.txt"
    fake_link = temp_base_dir / "fake_symlink.txt"
    fake_link.write_text("content", encoding="utf-8")
    orig_realpath = os.path.realpath
    monkeypatch.setattr(
        os.path,
        "realpath",
        lambda p, *a, **kw: str(escaping_target.resolve()) if str(fake_link) in str(p) else orig_realpath(p, *a, **kw),
    )
    with pytest.raises(ValueError, match="Symlink escapes|escapes base"):
        resolve_inside(temp_base_dir, "fake_symlink.txt")


def test_resolve_inside_positive_valid_and_legacy_absolute(temp_base_dir):
    """Positive: Valid relative file inside base and legacy absolute path inside base pass."""
    # Valid relative file
    doc_file = temp_base_dir / "statement.pdf"
    doc_file.write_text("dummy statement", encoding="utf-8")

    res_rel = resolve_inside(temp_base_dir, "statement.pdf")
    assert res_rel == doc_file.resolve()

    # Legacy absolute path inside base directory must be accepted!
    res_abs = resolve_inside(temp_base_dir, str(doc_file.resolve()))
    assert res_abs == doc_file.resolve()
