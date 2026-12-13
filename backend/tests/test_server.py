import os
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import cfg
from app.core.database import db
from app.core.security import user
from app.main import app
from app.schemas.requests import Join, Message
from app.services.chat_service import mention
from app.services.meeting_service import code


def test_mention():
    for text in ["@HelloBuddy", "@HELLOBUDDY, hey", "please @hellobuddy!"]:
        assert mention.search(text)
    for text in ["user@hellobuddy.com", "@hellobuddy2", "@hellobuddy_", "hi"]:
        assert not mention.search(text)


def test_inputs():
    Join(meetingCode=code())
    with pytest.raises(ValidationError):
        Message.model_validate(
            {"clientId": "a12345678", "content": "hey", "senderId": "someone"}
        )
    with pytest.raises(ValidationError):
        Join.model_validate({"meetingCode": {"$ne": None}})


@pytest.mark.skipif(
    not os.getenv("RUN_INTEGRATION"), reason="needs isolated LiveKit and MongoDB"
)
def test_flow(monkeypatch):
    assert cfg.mongodb_database.startswith("test_")
    for attr in ("nvidia_api_key", "deepgram_api_key", "internal_service_token"):
        monkeypatch.setattr(cfg, attr, "test-only-" * 4)
    monkeypatch.setattr(cfg, "livekit_agent_name", "test-no-worker")
    monkeypatch.setattr(cfg, "google_application_credentials", "")
    who = ["host"]

    async def fake():
        uid = who[0]
        u = {"firebaseUid": uid, "displayName": uid}
        await db.users.update_one({"firebaseUid": uid}, {"$set": u}, upsert=True)
        return u

    app.dependency_overrides[user] = fake
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        assert c.get("ready").status_code == 200
        assert c.post("webhooks/livekit", content="{}").status_code == 401
        m = c.post("meetings", json={"title": "Test"}).json()
        path = "meetings/" + m["meetingId"]
        who[0] = "stranger"
        assert c.get(path).status_code == 403
        assert (
            c.post("meetings/join", json={"meetingCode": m["meetingCode"]}).status_code
            == 200
        )
        assert c.post(path + "/end").status_code == 403
        assert c.get(path + "/messages").status_code == 403
        who[0] = "host"
        msg = {"clientId": str(uuid.uuid4()), "content": "hello"}
        ticket = c.post(path + "/ws-ticket").json()["ticket"]
        url = "/api/v1/ws/" + path + "?ticket=" + ticket
        with c.websocket_connect(url, headers={"origin": cfg.frontend_url}) as ws:
            assert ws.receive_json()["type"] == "agent.status"
            ws.send_json({"type": "chat.send", "data": msg})
            assert ws.receive_json()["type"] == "chat.message"
            assert ws.receive_json()["type"] == "chat.ack"
        from starlette.websockets import WebSocketDisconnect

        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect(url, headers={"origin": cfg.frontend_url}):
                pass
        assert c.post(path + "/messages", json=msg).status_code == 200
        assert len(c.get(path + "/messages").json()) == 1
        assert c.post(path + "/leave").status_code == 200
        import time

        from agent import assistant

        async def response(mid, name, text, links):
            assert mid == m["meetingId"] and name == "host"
            links.append({"url": "https://example.com", "title": "Test"})
            yield "A test reply"

        monkeypatch.setattr(assistant, "answer", response)
        question = {
            "clientId": str(uuid.uuid4()),
            "content": "@HelloBuddy search please",
        }
        saved = c.post(path + "/messages", json=question).json()
        for _ in range(50):
            result = c.get(
                path + "/messages", params={"after": saved["messageId"]}
            ).json()
            if result:
                break
            time.sleep(0.05)
        assert len(result) == 1 and result[0]["senderType"] == "assistant"
        assert result[0]["replyTo"] == saved["messageId"]
        assert result[0]["sources"][0]["title"] == "Test"
        assert c.get(path + "/agent/status").json()["status"] == "inactive"
        assert (
            len(
                c.get(
                    path + "/messages", params={"before": result[0]["messageId"]}
                ).json()
            )
            == 2
        )
        assert (
            c.post(
                path + "/agent/activate", json={"trigger": "manual", "host": True}
            ).status_code
            == 422
        )
        for _ in range(2):
            activation = c.post(path + "/agent/activate", json={"trigger": "manual"})
            assert activation.status_code == 200, activation.text
            assert activation.json()["status"] == "dispatching"
        assert c.post(path + "/agent/deactivate").status_code == 200
        assert c.get(path + "/agent/status").json()["status"] == "inactive"
        assert c.post(path + "/end").status_code == 200
        assert c.post(path + "/messages", json=msg).status_code == 409
        assert c.get(path).json()["status"] == "ended"
    app.dependency_overrides.clear()
