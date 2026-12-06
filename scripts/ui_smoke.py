from __future__ import annotations

import time
from io import BytesIO
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE_URL = os.getenv("SMOKE_BASE_URL", "http://127.0.0.1:8001")
SCREENSHOT = ROOT / "ui-app-preview.png"
APP_SCREENSHOT = ROOT / "ui-app-workspace.png"
COLLAB_SCREENSHOT = ROOT / "ui-collab-workspace.png"


def main() -> None:
    email = f"smoke-{int(time.time())}@example.com"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path=str(EDGE),
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.on("console", lambda message: print(f"BROWSER {message.type}: {message.text}"))
        page.on("pageerror", lambda error: print(f"PAGE ERROR: {error}"))
        page.goto(BASE_URL, wait_until="networkidle")
        page.get_by_role("tab", name="注册").click()
        page.locator("#register-email").fill(email)
        page.locator("#register-password").fill("password123")
        page.get_by_role("button", name="创建账号与默认知识库").click()
        page.locator("#app-view").wait_for(state="visible")
        page.locator("#kb-title").wait_for()

        page.locator("#create-workspace-button").click()
        page.locator("#workspace-name").fill("视觉测试团队")
        page.get_by_role("button", name="创建团队空间").click()
        page.locator("#workspace-select option", has_text="视觉测试团队").wait_for(
            state="attached"
        )
        page.get_by_role("button", name="团队成员").click()
        page.locator("#members-dialog").wait_for(state="visible")
        page.get_by_role("button", name="关闭").last.click()
        page.locator("#workspace-select").select_option(label="个人工作区")
        page.locator("#kb-title").wait_for()

        image = Image.new("RGB", (1600, 320), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 42)
        draw.text(
            (40, 70),
            "星河项目计划于二零二七年三月十五日发布，负责人是林晓。",
            font=font,
            fill="black",
        )
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        page.locator("#file-input").set_input_files(
            {
                "name": "项目通知图片.png",
                "mimeType": "image/png",
                "buffer": buffer.getvalue(),
            }
        )
        page.locator(".document-row").wait_for(timeout=15_000)
        page.locator(".status-badge.ready").first.wait_for(timeout=30_000)
        page.get_by_role("tab", name="问答").click()
        page.locator("#question-input").fill("项目什么时候发布，负责人是谁？")
        page.get_by_role("button", name="提问").click()
        page.locator(".citation-button").first.wait_for(timeout=15_000)
        page.screenshot(path=str(APP_SCREENSHOT), full_page=True)
        page.locator(".citation-button").first.click()
        page.locator("#citation-dialog").wait_for(state="visible")
        page.screenshot(path=str(SCREENSHOT), full_page=True)
        page.get_by_role("button", name="关闭").last.click()

        page.get_by_role("tab", name="协作").click()
        page.locator("#new-collab-page").click()
        page.locator("#collab-page-name").fill("团队实时知识卡")
        page.get_by_role("button", name="创建知识卡").click()
        page.wait_for_timeout(2500)
        print("COLLAB STATUS:", page.locator("#collab-status").inner_text())
        page.locator("#collab-status", has_text="已同步").wait_for(timeout=15_000)
        page.locator("#collab-editor").fill(
            "这是两个人可以同时编辑的知识卡。\n\n第一版结论已经同步。"
        )
        page.wait_for_timeout(1800)
        page.reload(wait_until="networkidle")
        page.locator("#app-view").wait_for(state="visible")
        page.get_by_role("tab", name="协作").click()
        page.locator("#collab-status", has_text="已同步").wait_for(timeout=15_000)
        page.wait_for_function(
            "() => document.querySelector('#collab-editor').value.includes('第一版结论已经同步')"
        )
        page.screenshot(path=str(COLLAB_SCREENSHOT), full_page=True)
        print(f"UI smoke passed: {email}")
        print(f"Screenshot: {SCREENSHOT}")
        print(f"Collaboration screenshot: {COLLAB_SCREENSHOT}")
        browser.close()


if __name__ == "__main__":
    main()
