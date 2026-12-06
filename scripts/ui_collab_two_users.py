from __future__ import annotations

import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BASE_URL = "http://127.0.0.1:8000"
SCREENSHOT = ROOT / "ui-collab-two-users.png"


def main() -> None:
    suffix = int(time.time())
    owner_http = httpx.Client(base_url=BASE_URL, timeout=20)
    member_http = httpx.Client(base_url=BASE_URL, timeout=20)
    owner_email = f"owner-{suffix}@example.com"
    member_email = f"member-{suffix}@example.com"
    owner_http.post(
        "/api/auth/register",
        json={"email": owner_email, "password": "password123"},
    ).raise_for_status()
    member_http.post(
        "/api/auth/register",
        json={"email": member_email, "password": "password123"},
    ).raise_for_status()
    workspace = owner_http.post(
        "/api/workspaces",
        json={"name": "双人实时测试团队"},
    ).json()
    member_id = member_http.get("/api/auth/me").json()["user"]["id"]
    owner_http.post(
        f"/api/workspaces/{workspace['id']}/members",
        json={"email": member_email, "role": "editor"},
    ).raise_for_status()
    owner_http.put(
        f"/api/knowledge-bases/{workspace['default_kb_id']}/access",
        json={"access_mode": "workspace", "members": []},
    ).raise_for_status()
    page = owner_http.post(
        f"/api/knowledge-bases/{workspace['default_kb_id']}/collab-pages",
        json={"title": "双人实时知识卡"},
    ).json()

    owner_cookie = owner_http.cookies.get("zhihui_session")
    member_cookie = member_http.cookies.get("zhihui_session")
    assert owner_cookie and member_cookie

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path=str(EDGE),
        )
        owner_context = browser.new_context(viewport={"width": 1200, "height": 850})
        member_context = browser.new_context(viewport={"width": 1200, "height": 850})
        for context, cookie in (
            (owner_context, owner_cookie),
            (member_context, member_cookie),
        ):
            context.add_cookies(
                [
                    {
                        "name": "zhihui_session",
                        "value": cookie,
                        "domain": "127.0.0.1",
                        "path": "/",
                    }
                ]
            )

        owner = owner_context.new_page()
        member = member_context.new_page()
        for current in (owner, member):
            current.goto(BASE_URL, wait_until="networkidle")
            current.locator("#app-view").wait_for(state="visible")
            current.locator("#workspace-select").select_option(label="双人实时测试团队")
            current.get_by_role("tab", name="协作").click()
            current.locator("#collab-status", has_text="已同步").wait_for(timeout=20_000)

        owner.locator("#collab-editor").fill("负责人写入：项目于三月发布。")
        member.wait_for_function(
            "() => document.querySelector('#collab-editor').value.includes('负责人写入')"
        )
        member.locator("#collab-editor").fill(
            "负责人写入：项目于三月发布。\n协作者补充：发布前需要完成权限测试。"
        )
        owner.wait_for_function(
            "() => document.querySelector('#collab-editor').value.includes('权限测试')"
        )
        assert page["id"], member_id
        member.screenshot(path=str(SCREENSHOT), full_page=True)
        print("Two-user collaboration sync passed")
        print(f"Screenshot: {SCREENSHOT}")
        browser.close()

    owner_http.close()
    member_http.close()


if __name__ == "__main__":
    main()
