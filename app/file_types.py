from __future__ import annotations


FILE_LIMITS = {
    ".pdf": 100 * 1024 * 1024,
    ".docx": 100 * 1024 * 1024,
    ".pptx": 100 * 1024 * 1024,
    ".xlsx": 50 * 1024 * 1024,
    ".csv": 50 * 1024 * 1024,
    ".txt": 20 * 1024 * 1024,
    ".md": 20 * 1024 * 1024,
    ".png": 20 * 1024 * 1024,
    ".jpg": 20 * 1024 * 1024,
    ".jpeg": 20 * 1024 * 1024,
    ".webp": 20 * 1024 * 1024,
}

ARCHIVE_LIMITS = {
    ".zip": 1 * 1024 * 1024 * 1024,
    ".7z": 1 * 1024 * 1024 * 1024,
    ".rar": 1 * 1024 * 1024 * 1024,
}

ALL_UPLOAD_LIMITS = {**FILE_LIMITS, **ARCHIVE_LIMITS}

ARCHIVE_MAX_FILES = 500
ARCHIVE_MAX_EXTRACTED_BYTES = 3 * 1024 * 1024 * 1024
ARCHIVE_MAX_ENTRY_RATIO = 200

