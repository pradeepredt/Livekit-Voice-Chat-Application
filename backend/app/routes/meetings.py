import re
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.core.database import db, people, public
from app.core.security import User, limit, member
from app.schemas.requests import Join, Title
from app.services.livekit_service import connection, disconnect_user
from app.services.meeting_service import create, finish

router = APIRouter(prefix="/meetings")


@router.post("")
async def new(form: Title, u: User):
    await limit("create:" + u["firebaseUid"], 10)
    return await create(form.title, u)


@router.post("/join")
async def join(form: Join, u: User):
    await limit("join:" + u["firebaseUid"], 30)
    m = await db.meetings.find_one(
        {"meetingCode": form.meetingCode, "status": "active"}, public
    )
    if not m:
        raise HTTPException(404, "Check the code. This meeting may have ended.")
    return connection(m, u)


@router.get("/history")
async def history(
    u: User,
    q: str = Query("", max_length=100),
    start: datetime | None = None,
    end: datetime | None = None,
    skip: int = Query(0, ge=0),
    size: int = Query(20, ge=1, le=50),
):
    uid = u["firebaseUid"]
    ids = await people.distinct("meetingId", {"userId": uid, "joinedAt": {"$ne": None}})
    query: dict = {
        "$or": [{"hostUid": uid}, {"meetingId": {"$in": ids}}],
        "status": {"$in": ["active", "ending", "ended"]},
    }
    if q:
        query["title"] = {"$regex": re.escape(q), "$options": "i"}
    if start and end:
        query["createdAt"] = {"$gte": start, "$lt": end}
    items = (
        await db.meetings.find(query, public)
        .sort("createdAt", -1)
        .skip(skip)
        .limit(size)
        .to_list()
    )
    for m in items:
        m["names"] = await people.distinct(
            "displayName", {"meetingId": m["meetingId"], "joinedAt": {"$ne": None}}
        )
    return items


@router.get("/{mid}")
async def details(mid: str, u: User):
    return await member(mid, u["firebaseUid"])


@router.get("/{mid}/participants")
async def participants(mid: str, u: User):
    await member(mid, u["firebaseUid"])
    return (
        await people.find({"meetingId": mid, "joinedAt": {"$ne": None}}, public)
        .sort("joinedAt", 1)
        .to_list()
    )


@router.post("/{mid}/token")
async def token(mid: str, u: User):
    return connection(await member(mid, u["firebaseUid"], active=True), u)


@router.post("/{mid}/leave")
async def leave(mid: str, u: User, sid: str | None = Query(None, max_length=128)):
    m = await member(mid, u["firebaseUid"])
    if m["status"] == "active":
        await disconnect_user(m["roomName"], u["firebaseUid"], sid)
    return {"ok": True}


@router.post("/{mid}/end")
async def end_meeting(mid: str, u: User):
    await finish(await member(mid, u["firebaseUid"], active=True, host=True))
    return {"ok": True}
