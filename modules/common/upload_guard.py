"""
Upload defense shared by every file-accepting endpoint.

read_upload_bytes() enforces, before any parser sees the content:
1. an extension allow-list (case-insensitive, taken from a sanitised filename),
2. a hard size limit, read in chunks so an oversized body is rejected without loading it all in memory,
3. a content signature check (magic bytes) for binary formats, so a renamed executable is refused.

safe_filename() strips directory parts, control characters and unsafe symbols from a client filename before
it is logged, stored or used to build a path.
"""
import os
import re
import unicodedata
from typing import Iterable, Optional

from fastapi import HTTPException, UploadFile, status

UPLOAD_CHUNK_BYTES = 1024 * 1024
DEFAULT_MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MASTER_DATA_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_FILENAME_LENGTH = 150

EXCEL_EXTENSIONS = frozenset({".xlsx", ".xlsm"})
XLSX_ONLY_EXTENSIONS = frozenset({".xlsx"})
EXCEL_OR_CSV_EXTENSIONS = frozenset({".xlsx", ".xlsm", ".xls", ".csv"})

# Leading bytes of each binary format. Text formats (.csv / .txt) have no signature and are checked for NUL bytes.
_ZIP_SIGNATURE = b"PK\x03\x04"
_OLE2_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
CONTENT_SIGNATURES = {
    ".xlsx": (_ZIP_SIGNATURE,),
    ".xlsm": (_ZIP_SIGNATURE,),
    ".docx": (_ZIP_SIGNATURE,),
    ".xls": (_OLE2_SIGNATURE,),
    ".doc": (_OLE2_SIGNATURE,),
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}
TEXT_EXTENSIONS = frozenset({".csv", ".txt"})

_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w.\- ()؀-ۿ]+", re.UNICODE)


def safe_filename(filename: Optional[str], default: str = "upload") -> str:
    """Basename of a client-supplied filename with path parts, control and unsafe characters removed."""
    name = unicodedata.normalize("NFC", filename or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = _UNSAFE_FILENAME_CHARS.sub("_", name).strip(" .")
    if not name:
        return default
    if len(name) > MAX_FILENAME_LENGTH:
        stem, ext = os.path.splitext(name)
        name = stem[: MAX_FILENAME_LENGTH - len(ext)] + ext
    return name


def file_extension(filename: Optional[str]) -> str:
    return os.path.splitext(safe_filename(filename))[1].lower()


def _coded_or_plain_detail(code: Optional[str], message_ar: str, fallback_en: str):
    if code:
        return {"code": code, "message": message_ar}
    return fallback_en


def validate_upload_extension(
    filename: Optional[str],
    allowed_extensions: Iterable[str],
    error_code: Optional[str] = None,
) -> str:
    """Returns the lower-case extension, or 415 when it is not in the allow-list."""
    allowed = {e.lower() for e in allowed_extensions}
    ext = file_extension(filename)
    if ext not in allowed:
        if allowed == {".xlsx"}:
            msg_ar = "نوع الملف غير مدعوم لاستيراد البيانات الأساسية. يُسمح بملفات .xlsx فقط."
        else:
            msg_ar = f"نوع الملف '{ext or 'غير معروف'}' غير مسموح به. الأنواع المسموحة: {', '.join(sorted(allowed))}."
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=_coded_or_plain_detail(
                error_code,
                msg_ar,
                f"File type '{ext or 'unknown'}' is not allowed. Allowed: {', '.join(sorted(allowed))}.",
            ),
        )
    return ext


def validate_content_signature(
    ext: str,
    content: bytes,
    error_code: Optional[str] = None,
) -> None:
    """415 when the bytes do not match the declared extension (e.g. an .exe renamed to .xlsx)."""
    signatures = CONTENT_SIGNATURES.get(ext)
    if signatures and not any(content.startswith(sig) for sig in signatures):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=_coded_or_plain_detail(
                error_code,
                f"محتوى الملف لا يطابق صيغة '{ext}'.",
                f"File content does not match its '{ext}' extension.",
            ),
        )
    if ext in TEXT_EXTENSIONS and b"\x00" in content[:8192]:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=_coded_or_plain_detail(
                error_code,
                f"محتوى الملف ثنائي وليس ملفاً نصياً من نوع '{ext}'.",
                f"File content is binary, not a '{ext}' text file.",
            ),
        )


async def read_limited(
    file: UploadFile,
    max_bytes: int,
    error_code: Optional[str] = None,
) -> bytes:
    """Reads the upload in chunks; 413 as soon as it exceeds max_bytes."""
    chunks = []
    total = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=_coded_or_plain_detail(
                    error_code,
                    f"حجم الملف يتجاوز الحد الأقصى المسموح به ({max_mb} ميجابايت).",
                    f"File exceeds the maximum allowed size of {max_mb} MB.",
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def read_upload_bytes(
    file: UploadFile,
    allowed_extensions: Iterable[str],
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
    *,
    file_type_code: Optional[str] = None,
    too_large_code: Optional[str] = None,
) -> bytes:
    """Extension allow-list + bounded read + signature check. Returns the file content."""
    ext = validate_upload_extension(file.filename, allowed_extensions, error_code=file_type_code)
    content = await read_limited(file, max_bytes, error_code=too_large_code)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_coded_or_plain_detail(
                file_type_code,
                "الملف المرفوع فارغ.",
                "Uploaded file is empty.",
            ),
        )
    validate_content_signature(ext, content, error_code=file_type_code)
    return content


def read_limited_sync(
    file: UploadFile,
    max_bytes: int,
    error_code: Optional[str] = None,
) -> bytes:
    """Synchronous bounded read for threadpooled ``def`` upload routes; 413 as soon as it exceeds max_bytes."""
    chunks = []
    total = 0
    while True:
        chunk = file.file.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=_coded_or_plain_detail(
                    error_code,
                    f"حجم الملف يتجاوز الحد الأقصى المسموح به ({max_mb} ميجابايت).",
                    f"File exceeds the maximum allowed size of {max_mb} MB.",
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)


def read_upload_bytes_sync(
    file: UploadFile,
    allowed_extensions: Iterable[str],
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
    *,
    file_type_code: Optional[str] = None,
    too_large_code: Optional[str] = None,
) -> bytes:
    """Synchronous extension allow-list + bounded read + signature check for ``def`` routes."""
    ext = validate_upload_extension(file.filename, allowed_extensions, error_code=file_type_code)
    content = read_limited_sync(file, max_bytes, error_code=too_large_code)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_coded_or_plain_detail(
                file_type_code,
                "الملف المرفوع فارغ.",
                "Uploaded file is empty.",
            ),
        )
    validate_content_signature(ext, content, error_code=file_type_code)
    return content


def read_master_data_excel_upload(
    file: UploadFile,
    max_bytes: int = MASTER_DATA_MAX_UPLOAD_BYTES,
) -> bytes:
    """
    Validates a master-data Excel upload synchronously (for threadpooled ``def`` routes):
    - ``.xlsx`` extension only (HTTP 415 ``MD_IMPORT_FILE_TYPE``)
    - Maximum size 5 MB by default, read in chunks (HTTP 413 ``MD_IMPORT_TOO_LARGE``)
    - Non-empty content (HTTP 400 ``MD_IMPORT_CORRUPT_FILE``)
    - ZIP/XLSX magic-byte header ``PK\\x03\\x04`` (HTTP 415 ``MD_IMPORT_FILE_TYPE``)
    """
    ext = validate_upload_extension(
        file.filename,
        XLSX_ONLY_EXTENSIONS,
        error_code="MD_IMPORT_FILE_TYPE",
    )
    content = read_limited_sync(
        file,
        max_bytes,
        error_code="MD_IMPORT_TOO_LARGE",
    )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MD_IMPORT_CORRUPT_FILE",
                "message": "الملف المرفوع فارغ.",
            },
        )
    validate_content_signature(
        ext,
        content,
        error_code="MD_IMPORT_FILE_TYPE",
    )
    return content
