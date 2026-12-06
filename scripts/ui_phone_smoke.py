from __future__ import annotations

import time
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE_URL = "http://127.0.0.1:8000"


def main() -> None:
    phone = f"+86139{int(time.time()) % 100000000:08d}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=str(EDGE))
        page = browser.new_page(viewport={"width": 1200, "height": 850})
        page.goto(BASE_URL, wait_until="networkidle")
        page.get_by_role("tab", name="手机").click()
        page.locator("#phone-number").fill(phone)
        page.locator("#send-phone-code").click()
        page.wait_for_function(
            "() => document.querySelector('#phone-code').value.length === 6"
        )
        page.get_by_role("button", name="手机号登录 / 注册").click()
        page.locator("#app-view").wait_for(state="visible")
        assert page.locator("#user-email").inner_text() == phone
        print("Phone login UI smoke passed")
        browser.close()


if __name__ == "__main__":
    main()
