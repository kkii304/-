from __future__ import annotations

import json
import urllib.request

from .config import Settings


def send_phone_code(
    *,
    settings: Settings,
    phone: str,
    code: str,
    purpose: str,
) -> str:
    if settings.sms_webhook_url:
        payload = {
            "phone": phone,
            "code": code,
            "purpose": purpose,
            "template": "zhihui_login_code",
        }
        request = urllib.request.Request(
            settings.sms_webhook_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                **(
                    {"Authorization": f"Bearer {settings.sms_api_key}"}
                    if settings.sms_api_key
                    else {}
                ),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.status >= 300:
                    raise RuntimeError(f"SMS webhook returned {response.status}")
        except Exception as exc:
            raise RuntimeError(f"短信发送失败：{exc}") from exc
        return "sms_webhook"

    path = settings.data_dir / "dev_outbox.jsonl"
    with path.open("a", encoding="utf-8") as outbox:
        outbox.write(
            json.dumps(
                {
                    "channel": "sms",
                    "to": phone,
                    "purpose": purpose,
                    "code": code,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    return "dev_outbox"
