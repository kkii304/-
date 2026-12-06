from __future__ import annotations

import os
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ELECTRON = ROOT / "desktop" / "node_modules" / "electron" / "dist" / "electron.exe"
EXECUTABLE = Path(os.getenv("DESKTOP_EXE", str(ELECTRON)))
SCREENSHOT = ROOT / "ui-desktop-preview.png"


def main() -> None:
    environment = {
        **os.environ,
        "ZHIHUI_APP_URL": "http://127.0.0.1:8000",
    }
    process = subprocess.Popen(
        [
            str(EXECUTABLE),
            "--remote-debugging-port=9222",
            *(
                []
                if EXECUTABLE.name == "知汇.exe"
                else [str(ROOT / "desktop")]
            ),
        ],
        env=environment,
    )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.3)
        else:
            raise RuntimeError("Electron debugging endpoint did not start")
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp("http://127.0.0.1:9222")
            context = browser.contexts[0]
            window = context.pages[0]
            window.wait_for_selector("#auth-view", timeout=30_000)
            assert window.title() == "知汇 KnowledgeHub"
            window.screenshot(path=str(SCREENSHOT))
            print("Desktop Electron smoke passed")
            print(f"Screenshot: {SCREENSHOT}")
            browser.close()
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    main()
