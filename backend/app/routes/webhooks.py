from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from livekit import api

from app.core.config import cfg, now
from app.core.database import db, people, public
from app.services.meeting_service import finish, joined, left

router = APIRouter()


@router.post("/webhooks/livekit")
async def webhook(request: Request):
    receiver = api.WebhookReceiver(
        api.TokenVerifier(cfg.livekit_api_key, cfg.livekit_api_secret)
    )
    try:
        event = receiver.receive(
            (await request.body()).decode(), request.headers["authorization"]
        )
    except Exception:
        raise HTTPException(401, "Invalid webhook")
    if await db.events.find_one({"_id": event.id}):
        return {"ok": True}
    m = await db.meetings.find_one(
        {"roomName": event.room.name, "status": {"$in": ["active", "ending"]}}, public
    )
    if not m or (event.room.sid and m.get("roomSid") != event.room.sid):
        return {"ok": True}
    mid = m["meetingId"]
    p = event.participant
    at = datetime.fromtimestamp(event.created_at, UTC)
    match event.event:
        case "room_finished":
            await finish(m, False)
        case "room_started":
            await db.meetings.update_one(
                {"meetingId": mid}, {"$set": {"roomStartedAt": at}}
            )
        case "participant_joined":
            await joined(m, p)
        case "participant_left" if p.identity.startswith("u:"):
            await joined(m, p)
            await left(mid, p.sid, at)
        case "track_published" | "track_unpublished" if p.identity.startswith("u:"):
            op = "$addToSet" if event.event == "track_published" else "$pull"
            await people.update_one(
                {
                    "meetingId": mid,
                    "sid": p.sid,
                    "leftAt": None,
                    "lastTrackAt": {"$not": {"$gt": at}},
                },
                {op: {"tracks": event.track.sid}, "$set": {"lastTrackAt": at}},
            )
    await db.events.update_one(
        {"_id": event.id},
        {"$setOnInsert": {"expires": now() + timedelta(days=2)}},
        upsert=True,
    )
    return {"ok": True}
