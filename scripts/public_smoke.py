from __future__ import annotations

import os
import time
import uuid

import httpx


base_url = os.getenv("PUBLIC_URL", "").strip().rstrip("/")
if not base_url.startswith("https://"):
    raise SystemExit("Set PUBLIC_URL to the deployed https:// address.")

email = f"public-smoke-{uuid.uuid4().hex[:12]}@example.invalid"
password = f"Smoke-{uuid.uuid4().hex}"
client = httpx.Client(base_url=base_url, timeout=60, follow_redirects=True)
deleted = False


def require(response: httpx.Response, expected: int = 200) -> httpx.Response:
    if response.status_code != expected:
        raise RuntimeError(
            f"{response.request.method} {response.request.url} returned "
            f"{response.status_code}: {response.text[:500]}"
        )
    return response


try:
    root = require(client.get("/"))
    assert "知汇" in root.text
    require(client.get("/api/health"))
    require(
        client.post(
            "/api/auth/register",
            json={"email": email, "password": password},
        ),
        201,
    )
    knowledge_bases = require(client.get("/api/knowledge-bases")).json()["items"]
    kb_id = knowledge_bases[0]["id"]
    uploaded = require(
        client.post(
            f"/api/knowledge-bases/{kb_id}/documents",
            files={
                "file": (
                    "公网验收.txt",
                    "项目代号：知汇公网验收。负责人：林晓。".encode("utf-8"),
                    "text/plain",
                )
            },
        ),
        202,
    ).json()

    deadline = time.monotonic() + 90
    document = None
    while time.monotonic() < deadline:
        documents = require(
            client.get(f"/api/knowledge-bases/{kb_id}/documents")
        ).json()["items"]
        document = next(
            (item for item in documents if item["id"] == uploaded["id"]),
            None,
        )
        if document and document["status"] in {"ready", "failed"}:
            break
        time.sleep(1)
    if not document or document["status"] != "ready":
        raise RuntimeError(f"Uploaded document did not become ready: {document}")

    answer = require(
        client.post(
            f"/api/knowledge-bases/{kb_id}/ask",
            json={"question": "项目负责人是谁？", "top_k": 5},
        )
    ).json()
    if "林晓" not in answer["answer"] or not answer["citations"]:
        raise RuntimeError(f"Unexpected retrieval answer: {answer}")

    page = require(
        client.post(
            f"/api/knowledge-bases/{kb_id}/collab-pages",
            json={"title": "公网协同验收"},
        ),
        201,
    ).json()
    token = require(client.get(f"/api/collab-pages/{page['id']}/token")).json()
    if token["transport"] != "http":
        raise RuntimeError(f"Unexpected collaboration transport: {token['transport']}")
    require(
        client.post(
            f"/api/collab-pages/{page['id']}/http-updates",
            json={"update": "AQID"},
        ),
        201,
    )
    state = require(
        client.get(f"/api/collab-pages/{page['id']}/http-state")
    ).json()
    if not state["items"] or state["items"][0]["update_data"] != "AQID":
        raise RuntimeError(f"HTTP collaboration state was not persisted: {state}")

    require(
        client.request(
            "DELETE",
            "/api/account",
            json={"confirmation": "DELETE"},
        )
    )
    deleted = True
    require(client.get("/api/auth/me"), 401)
    print(f"Public smoke test passed: {base_url}")
finally:
    if not deleted:
        try:
            client.request(
                "DELETE",
                "/api/account",
                json={"confirmation": "DELETE"},
            )
        except Exception:
            pass
    client.close()
