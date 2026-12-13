import json
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from agent.assistant import answer
from app.core.database import db, people, public
from app.core.security import User, internal, member
from app.schemas.requests import Activate, State, Turn
from app.services.chat_service import store
from app.services.dispatch_service import activate, deactivate, state, status

router = APIRouter()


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
