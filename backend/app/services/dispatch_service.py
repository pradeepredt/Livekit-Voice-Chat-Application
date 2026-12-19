import json
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from livekit import api

from app.core.config import cfg, now
from app.core.database import db, public
from app.core.security import limit
from app.core.tracing import carrier, stage
from app.services.livekit_service import livekit
from app.websocket.manager import broadcast


def status(mid: str, state: str):
    return {
        "meetingId": mid,
        "agentName": cfg.livekit_agent_name,
        "status": state,
        "cooldown": cfg.agent_activation_cooldown_seconds,
    }


async def state(mid: str, sid: str, value: str):
    if value in ("inactive", "error"):
        raise ValueError()
    result = await db.meetings.update_one(
        {"meetingId": mid, "agentSessionId": sid, "status": "active"},
        {"$set": {"agentState": value, "agentUpdatedAt": now()}},
    )
    if not result.matched_count:
        raise HTTPException(409, "Session expired")
    await broadcast(mid, "agent.status", status(mid, value))


async def deactivate(m: dict, failed=False, remove=True):
    mid = m["meetingId"]
    sid = m.get("agentSessionId")
    if not sid:
        return
    session = await db.agent_sessions.find_one({"agentSessionId": sid})
    if remove and session:
        async with livekit() as lk:
            try:
                for d in await lk.agent_dispatch.list_dispatch(m["roomName"]):
                    if d.agent_name == cfg.livekit_agent_name and (
                        d.id == session.get("dispatchId") or sid in d.metadata
                    ):
                        await lk.agent_dispatch.delete_dispatch(d.id, m["roomName"])
            except api.TwirpError as exc:
                if exc.code != "not_found":
                    raise
    value = "error" if failed else "inactive"
    await db.agent_sessions.update_one(
        {"agentSessionId": sid},
        {"$set": {"endedAt": now(), "status": "failed" if failed else "completed"}},
    )
    changed = await db.meetings.update_one(
        {"meetingId": mid, "agentSessionId": sid},
        {"$set": {"agentState": value}, "$unset": {"agentSessionId": ""}},
    )
    if changed.modified_count:
        await broadcast(mid, "agent.status", status(mid, value))
        await broadcast(
            mid,
            "agent.error" if failed else "agent.deactivated",
            {"message": "Voice assistant unavailable. Try again."} if failed else {},
        )


async def activate(m: dict, uid: str, trigger: str):
    mid = m["meetingId"]
    if m["agentState"] not in ("inactive", "error"):
        return status(mid, m["agentState"])
    if not (cfg.deepgram_api_key and cfg.nvidia_api_key and cfg.internal_service_token):
        raise HTTPException(503, "Voice providers are not configured.")
    await limit("activate:" + uid, 12)
    sid = str(uuid4())
    at = now()
    changes = {
        "agentSessionId": sid,
        "agentState": "dispatching",
        "agentUpdatedAt": at,
        "activatedAt": at,
        "agentUsed": True,
    }
    if not (
        await db.meetings.update_one(
            {
                "meetingId": mid,
                "status": "active",
                "agentState": {"$in": ["inactive", "error"]},
                "$or": [
                    {"activatedAt": {"$exists": False}},
                    {
                        "activatedAt": {
                            "$lt": at
                            - timedelta(seconds=cfg.agent_activation_cooldown_seconds)
                        }
                    },
                ],
            },
            {"$set": changes},
        )
    ).modified_count:
        current = await db.meetings.find_one({"meetingId": mid}, public)
        if current and current["agentState"] not in ("inactive", "error"):
            return status(mid, current["agentState"])
        raise HTTPException(429, "Please wait before calling Buddy again.")
    m.update(changes)
    await db.agent_sessions.insert_one(
        {
            "meetingId": mid,
            "agentSessionId": sid,
            "triggeredBy": uid,
            "triggerType": trigger,
            "startedAt": at,
            "status": "active",
            "webSearchCount": 0,
        }
    )
    await broadcast(mid, "agent.activated", status(mid, "dispatching"))
    try:
        async with livekit() as lk:
            room = m["roomName"]
            for dispatch in await lk.agent_dispatch.list_dispatch(room):
                if dispatch.agent_name == cfg.livekit_agent_name:
                    await lk.agent_dispatch.delete_dispatch(dispatch.id, room)
            participants = (
                await lk.room.list_participants(api.ListParticipantsRequest(room=room))
            ).participants
            if any(p.identity.startswith("buddy:") for p in participants):
                raise RuntimeError("Previous session closing")
            with stage("agent.dispatch"):
                dispatch = await lk.agent_dispatch.create_dispatch(
                    api.CreateAgentDispatchRequest(
                        room=room,
                        agent_name=cfg.livekit_agent_name,
                        metadata=json.dumps(
                            {"mid": mid, "sid": sid, "trace": carrier()}
                        ),
                    )
                )
            await db.agent_sessions.update_one(
                {"agentSessionId": sid}, {"$set": {"dispatchId": dispatch.id}}
            )
    except Exception:
        await deactivate(m, failed=True, remove=False)
        raise HTTPException(503, "Couldn’t start Buddy. Please retry.")
    return status(mid, "dispatching")
