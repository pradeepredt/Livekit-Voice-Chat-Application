from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app.core import security
from app.core.config import cfg
from app.main import app, lifespan


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/users/me", None),
        ("POST", "/users/sync", None),
        ("PATCH", "/users/me", {"displayName": "Someone"}),
        ("POST", "/meetings", {"title": "Private"}),
        ("POST", "/meetings/join", {"meetingCode": "abc-defg-hij"}),
        ("GET", "/meetings/history", None),
        ("GET", "/meetings/private", None),
        ("GET", "/meetings/private/participants", None),
        ("GET", "/meetings/private/messages", None),
        (
            "POST",
            "/meetings/private/messages",
            {"clientId": "12345678", "content": "hi"},
        ),
        ("POST", "/meetings/private/token", None),
        ("POST", "/meetings/private/leave", None),
        ("POST", "/meetings/private/end", None),
        ("POST", "/meetings/private/ws-ticket", None),
        ("GET", "/meetings/private/agent/status", None),
        ("POST", "/meetings/private/agent/activate", {"trigger": "manual"}),
        ("POST", "/meetings/private/agent/deactivate", None),
        ("POST", "/internal/private/session/status", {"status": "listening"}),
        ("POST", "/internal/private/session/turn", {"identity": "u:me", "text": "hi"}),
    ],
)
def test_anonymous_requests_are_denied(method, path, body):
    # No lifespan: these requests must be rejected before any external service call.
    response = TestClient(app).request(method, "/api/v1" + path, json=body)
    assert response.status_code in (401, 403)
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_revoked_token_rejected_before_database_access(monkeypatch):
    verify = Mock(side_effect=ValueError("revoked"))
    users = SimpleNamespace(find_one_and_update=AsyncMock())
    monkeypatch.setattr(security.auth, "verify_id_token", verify)
    monkeypatch.setattr(security, "init_firebase", lambda: None)
    monkeypatch.setattr(security, "db", SimpleNamespace(users=users))
    token = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test-token")
    with pytest.raises(HTTPException) as error:
        await security.user(token)
    assert error.value.status_code == 401
    assert verify.call_args.kwargs["check_revoked"] is True
    users.find_one_and_update.assert_not_awaited()


@pytest.mark.asyncio
async def test_meeting_authorization(monkeypatch):
    meeting = {"hostUid": "host", "status": "active"}
    monkeypatch.setattr(
        security,
        "db",
        SimpleNamespace(
            meetings=SimpleNamespace(find_one=AsyncMock(return_value=meeting))
        ),
    )
    participant = AsyncMock(return_value=None)
    monkeypatch.setattr(security, "people", SimpleNamespace(find_one=participant))
    with pytest.raises(HTTPException) as error:
        await security.member("room", "stranger")
    assert error.value.status_code == 403
    participant.return_value = {"joinedAt": "previously"}
    assert await security.member("room", "participant") == meeting
    with pytest.raises(HTTPException):
        await security.member("room", "participant", host=True)
    assert await security.member("room", "host", host=True) == meeting


@pytest.mark.asyncio
async def test_production_rejects_insecure_public_urls(monkeypatch):
    monkeypatch.setattr(cfg, "app_env", "production")
    monkeypatch.setattr(cfg, "livekit_api_secret", "test-only-" * 4)
    monkeypatch.setattr(cfg, "internal_service_token", "test-only-" * 4)
    monkeypatch.setattr(cfg, "frontend_url", "http://localhost:5173")
    with pytest.raises(RuntimeError, match="Production requires HTTPS"):
        async with lifespan(app):
            pytest.fail("Insecure production settings were accepted")


def test_unsigned_webhook_rejected():
    response = TestClient(app).post("/api/v1/webhooks/livekit", content="{}")
    assert response.status_code == 401
