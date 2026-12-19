import json
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from agent.assistant import answer
from app.core.config import now
from app.core.database import db, people, public
from app.core.security import User, internal, member
from app.schemas.requests import Activate, AudioUsage, State, Turn
from app.services.chat_service import store
from app.services.dispatch_service import activate, deactivate, state, status
from app.services.usage import attribution, persist

router = APIRouter()


@router.post("/internal/{mid}/{sid}/usage")
async def audio_usage(mid: str, sid: str, form: AudioUsage, _=Depends(internal)):
    # Final audio can arrive just after the host dismisses the agent.
    current = now()
    grace = timedelta(minutes=2)
    session_row = await db.agent_sessions.find_one(
        {
            "meetingId": mid,
            "agentSessionId": sid,
            "$or": [{"endedAt": None}, {"endedAt": {"$gte": current - grace}}],
        }
    )
    uid = form.identity[2:]
    if (
        not session_row
        or not current - grace <= form.at <= current + timedelta(seconds=10)
        or form.at < session_row["startedAt"] - timedelta(seconds=10)
        or not await people.find_one(
            {"meetingId": mid, "userId": uid, "joinedAt": {"$ne": None}}
        )
    ):
        raise HTTPException(403)
    await persist(
        {
            "_id": sid + ":" + str(form.eventId),
            "uid": uid,
            "meetingId": mid,
            "sessionId": sid,
            "at": form.at,
            "channel": "voice",
            "kind": form.kind,
            "milliseconds": form.milliseconds,
            "traceId": form.traceId,
        }
    )
    return {"ok": True}


@router.post("/meetings/{mid}/agent/activate")
async def call(mid: str, form: Activate, u: User):
    uid = u["firebaseUid"]
    return await activate(await member(mid, uid, active=True), uid, form.trigger)


@router.post("/meetings/{mid}/agent/deactivate")
async def dismiss(mid: str, u: User):
    await deactivate(await member(mid, u["firebaseUid"], host=True, active=True))
    return status(mid, "inactive")


@router.get("/meetings/{mid}/agent/status")
async def check(mid: str, u: User):
    return status(mid, (await member(mid, u["firebaseUid"]))["agentState"])


async def session(mid: str, sid: str, _=Depends(internal)):
    m = await db.meetings.find_one(
        {"meetingId": mid, "agentSessionId": sid, "status": "active"}, public
    )
    if not m:
        raise HTTPException(409)
    return m


@router.post("/internal/{mid}/{sid}/status")
async def update(mid: str, sid: str, form: State, m=Depends(session)):
    if form.status in ("inactive", "error"):
        await deactivate(m, failed=form.status == "error", remove=False)
    else:
        await state(mid, sid, form.status)
    return {"ok": True}


@router.post("/internal/{mid}/{sid}/turn")
async def voice(mid: str, sid: str, form: Turn, m=Depends(session)):
    p = await people.find_one(
        {"meetingId": mid, "userId": form.identity.removeprefix("u:"), "leftAt": None}
    )
    if not p:
        raise HTTPException(403)

    async def generate():
        async def change(value):
            await state(mid, sid, value)

        links = []
        try:
            with attribution(mid, p["userId"], "voice"):
                async for fragment in answer(
                    mid, p["displayName"], form.text, links, change
                ):
                    yield json.dumps({"text": fragment}) + "\n"
            if links:
                await db.agent_sessions.update_one(
                    {"agentSessionId": sid}, {"$inc": {"webSearchCount": 1}}
                )
                await store(
                    mid, "Sources for my spoken answer", str(uuid4()), sources=links
                )
        except Exception:
            yield json.dumps({"error": True}) + "\n"

    return StreamingResponse(generate(), media_type="application/x-ndjson")
