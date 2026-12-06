from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from .config import BASE_DIR, Settings


class OcrUnavailable(RuntimeError):
    pass


WINDOWS_OCR_SCRIPT = BASE_DIR / "scripts" / "windows_ocr.ps1"


def _normalize_ocr_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _run_windows_ocr(image_path: Path, settings: Settings) -> str:
    if sys.platform != "win32" or not WINDOWS_OCR_SCRIPT.exists():
        raise OcrUnavailable("Windows OCR 不可用")
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise OcrUnavailable("找不到 PowerShell，无法调用 Windows OCR")
    command = [
        powershell,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(WINDOWS_OCR_SCRIPT),
        "-ImagePath",
        str(image_path),
    ]
    if settings.ocr_language:
        command.extend(["-Language", settings.ocr_language])
    result = subprocess.run(
        command,
        capture_output=True,
        timeout=settings.ocr_timeout_seconds,
        check=False,
    )
    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")
    if result.returncode != 0:
        raise OcrUnavailable(f"Windows OCR 失败：{stderr.strip()[:400]}")
    text = _normalize_ocr_text(stdout)
    if not text:
        raise OcrUnavailable("OCR 没有识别出文字")
    return text


def _run_tesseract(image_path: Path, settings: Settings) -> str:
    executable = shutil.which("tesseract")
    if not executable:
        raise OcrUnavailable("系统未安装 Tesseract OCR")
    command = [executable, str(image_path), "stdout", "--psm", "6"]
    if settings.ocr_language:
        command.extend(["-l", settings.ocr_language])
    result = subprocess.run(
        command,
        capture_output=True,
        timeout=settings.ocr_timeout_seconds,
        check=False,
    )
    if result.returncode != 0:
        raise OcrUnavailable(
            result.stderr.decode("utf-8", errors="replace").strip()[:400]
            or "Tesseract OCR 执行失败"
        )
    text = _normalize_ocr_text(result.stdout.decode("utf-8", errors="replace"))
    if not text:
        raise OcrUnavailable("OCR 没有识别出文字")
    return text


def ocr_available(settings: Settings) -> bool:
    backend = settings.ocr_backend
    if backend == "off":
        return False
    if backend == "windows":
        return sys.platform == "win32" and WINDOWS_OCR_SCRIPT.exists()
    if backend == "tesseract":
        return shutil.which("tesseract") is not None
    return (
        (sys.platform == "win32" and WINDOWS_OCR_SCRIPT.exists())
        or shutil.which("tesseract") is not None
    )


def ocr_image(image_path: Path, settings: Settings) -> str:
    backend = settings.ocr_backend
    if backend == "off":
        raise OcrUnavailable("OCR 已关闭")
    if backend == "windows":
        return _run_windows_ocr(image_path, settings)
    if backend == "tesseract":
        return _run_tesseract(image_path, settings)

    if sys.platform == "win32" and WINDOWS_OCR_SCRIPT.exists():
        try:
            return _run_windows_ocr(image_path, settings)
        except OcrUnavailable:
            if shutil.which("tesseract"):
                return _run_tesseract(image_path, settings)
            raise
    return _run_tesseract(image_path, settings)
