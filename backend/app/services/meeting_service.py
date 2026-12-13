import asyncio
import logging
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from livekit import api

from app.core.config import now
from app.core.database import db, people, public
from app.services.livekit_service import connection, current, livekit
from app.websocket.manager import broadcast


def code():
    letters = "abcdefghijkmnpqrstuvwxyz23456789"
    return "-".join(
        "".join(secrets.choice(letters) for _ in range(n)) for n in (3, 4, 3)
    )


async def create(title: str, u: dict):
    mid = str(uuid4())
    m: dict = {
        "meetingId": mid,
        "meetingCode": code(),
        "roomName": "room-" + mid,
        "title": title,
        "hostUid": u["firebaseUid"],
        "hostName": u["displayName"],
        "createdAt": now(),
        "startedAt": None,
        "endedAt": None,
        "status": "creating",
        "agentState": "inactive",
        "agentUsed": False,
        "participantCount": 0,
        "messageCount": 0,
        "durationSeconds": 0,
    }
    await db.meetings.insert_one(m.copy())
    try:
        async with livekit() as lk:
            room = await lk.room.create_room(
                api.CreateRoomRequest(
                    name=m["roomName"], empty_timeout=300, departure_timeout=20
                )
            )
    except Exception:
        await db.meetings.delete_one({"meetingId": mid})
        raise HTTPException(503, "Couldn’t create the video room. Try again.")
    m.update(status="active", roomSid=room.sid, roomStartedAt=now())
    await db.meetings.update_one({"meetingId": mid}, {"$set": m})
    return connection(m, u)


async def joined(m: dict, p):
    if not p.identity.startswith("u:") or not p.sid:
        return
    uid = p.identity[2:]
    mid = m["meetingId"]
    when = datetime.fromtimestamp(p.joined_at, UTC) if p.joined_at else now()
    key = {"meetingId": mid, "sid": p.sid}
    row = await people.find_one(key)
    if row and row.get("joinedAt"):
        return
    user = await db.users.find_one({"firebaseUid": uid})
    if not user:
        return
    data: dict = {
        "userId": uid,
        "displayName": p.name or user["displayName"],
        "role": "host" if uid == m["hostUid"] else "participant",
        "photoURL": user.get("photoURL"),
        "joinedAt": when,
    }
    if row and row.get("leftAt"):
        data["durationSeconds"] = max(0, int((row["leftAt"] - when).total_seconds()))
    await people.update_one(
        key, {"$set": data, "$setOnInsert": {"leftAt": None}}, upsert=True
    )
    await db.meetings.update_one(
        {"meetingId": mid, "startedAt": None}, {"$set": {"startedAt": when}}
    )
    count = len(
        await people.distinct("userId", {"meetingId": mid, "joinedAt": {"$ne": None}})
    )
    await db.meetings.update_one(
        {"meetingId": mid}, {"$max": {"participantCount": count}}
    )
    if not row or not row.get("leftAt"):
        await broadcast(mid, "participant.joined", data)


async def left(mid: str, sid: str, when: datetime):
    key = {"meetingId": mid, "sid": sid}
    row = await people.find_one(key)
    if not row:
        await people.update_one(key, {"$setOnInsert": {"leftAt": when}}, upsert=True)
        return
    if row.get("leftAt"):
        return
    seconds = max(0, int((when - row["joinedAt"]).total_seconds()))
    await people.update_one(key, {"$set": {"leftAt": when, "durationSeconds": seconds}})
    await broadcast(mid, "participant.left", {"userId": row["userId"]})


async def finish(m: dict, delete: bool = True):
    from app.services.dispatch_service import deactivate

    mid = m["meetingId"]
    if m["status"] == "ended":
        return
    await db.meetings.update_one(
        {"meetingId": mid, "status": "active"}, {"$set": {"status": "ending"}}
    )
    if m["agentState"] != "inactive":
        await deactivate(m, remove=delete)
    if delete:
        try:
            async with livekit() as lk:
                await lk.room.delete_room(api.DeleteRoomRequest(room=m["roomName"]))
        except api.TwirpError as e:
            if e.code != "not_found":
                raise
    t = now()
    async for row in people.find({"meetingId": mid, "leftAt": None}):
        await left(mid, row["sid"], t)
    changes = {
        "status": "ended",
        "endedAt": t,
        "durationSeconds": max(
            0, int((t - (m["startedAt"] or m["createdAt"])).total_seconds())
        ),
        "agentState": "inactive",
    }
    result = await db.meetings.update_one(
        {"meetingId": mid, "status": "ending"}, {"$set": changes}
    )
    if result.modified_count:
        await broadcast(mid, "meeting.ended", changes)
        from agent.assistant import forget

        forget(mid)


async def sync_room(m: dict):
    from app.services.dispatch_service import deactivate

    mid = m["meetingId"]
    if m["status"] == "ending":
        return await finish(m)
    try:
        participants = await current(m["roomName"])
    except api.TwirpError as e:
        if e.code == "not_found":
            return await finish(m, False)
        raise
    active = {
        p.sid: p
        for p in participants
        if p.identity.startswith("u:") and p.state == api.ParticipantInfo.ACTIVE
    }
    for p in active.values():
        await joined(m, p)
    async for row in people.find({"meetingId": mid, "leftAt": None}):
        if row["sid"] not in active and row["joinedAt"] < now() - timedelta(seconds=10):
            await left(mid, row["sid"], now())
    if not active and m["startedAt"]:
        latest = await people.find_one({"meetingId": mid}, sort=[("leftAt", -1)])
        if (
            latest
            and latest.get("leftAt")
            and latest["leftAt"] < now() - timedelta(seconds=15)
        ):
            return await finish(m)
    if m["agentState"] not in ("inactive", "error") and m.get(
        "agentUpdatedAt", now()
    ) < now() - timedelta(seconds=35):
        await deactivate(m, failed=True)


async def reconcile():
    while True:
        try:
            async for m in db.meetings.find(
                {"status": {"$in": ["active", "ending"]}}, public
            ):
                try:
                    await asyncio.wait_for(sync_room(m), 10)
                except Exception as e:
                    logging.getLogger(__name__).warning(
                        "room_sync_failed_%s", type(e).__name__
                    )
        except Exception:
            logging.getLogger(__name__).warning("reconciliation_unavailable")
        await asyncio.sleep(5)
