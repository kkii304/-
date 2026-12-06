from __future__ import annotations

import json
import smtplib
from email.message import EmailMessage

from .config import Settings


def smtp_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def send_email(
    *,
    settings: Settings,
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> str:
    if not smtp_configured(settings):
        path = settings.data_dir / "dev_outbox.jsonl"
        with path.open("a", encoding="utf-8") as outbox:
            outbox.write(
                json.dumps(
                    {
                        "to": recipient,
                        "subject": subject,
                        "text": text_body,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        return "dev_outbox"

    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)
    return "smtp"
