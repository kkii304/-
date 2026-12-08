from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def cross_origin_settings(settings: Settings) -> Settings:
    return replace(
        settings,
        cookie_secure=True,
        cookie_samesite="none",
        cors_allow_origins=("https://kkii304.github.io",),
    )


def test_allowed_origin_can_use_credentials(settings: Settings) -> None:
    origin = "https://kkii304.github.io"
    with TestClient(create_app(cross_origin_settings(settings))) as client:
        preflight = client.options(
            "/api/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == origin
        assert preflight.headers["access-control-allow-credentials"] == "true"

        response = client.post(
            "/api/auth/register",
            headers={"Origin": origin},
            json={"email": "pages@example.com", "password": "password123"},
        )
        assert response.status_code == 201
        assert response.headers["access-control-allow-origin"] == origin
        token = response.json()["session_token"]
        assert token
        cookie = response.headers["set-cookie"].lower()
        assert "samesite=none" in cookie
        assert "secure" in cookie

        client.cookies.clear()
        me = client.get(
            "/api/auth/me",
            headers={"Origin": origin, "Authorization": f"Bearer {token}"},
        )
        assert me.status_code == 200
        assert me.json()["user"]["email"] == "pages@example.com"


def test_disallowed_origin_cannot_change_data(settings: Settings) -> None:
    with TestClient(create_app(cross_origin_settings(settings))) as client:
        response = client.post(
            "/api/auth/register",
            headers={"Origin": "https://attacker.example"},
            json={"email": "blocked@example.com", "password": "password123"},
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "请求来源未获授权"
