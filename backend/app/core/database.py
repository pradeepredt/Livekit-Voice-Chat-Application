from pymongo import AsyncMongoClient

from app.core.config import cfg, now

if not cfg.mongodb_uri.strip():
    raise RuntimeError("Set MONGODB_URI in backend/.env to your MongoDB Atlas URI.")

client: AsyncMongoClient = AsyncMongoClient(
    cfg.mongodb_uri, tz_aware=True, serverSelectionTimeoutMS=4000
)
db = client[cfg.mongodb_database]
people = db.meeting_participants
public = {"_id": 0}


async def init_db():
    await db.command("ping")
    for col, keys in [
        (db.users, ["firebaseUid"]),
        (db.meetings, ["meetingId", "roomName", "meetingCode"]),
        (db.messages, ["messageId"]),
        (db.agent_sessions, ["agentSessionId"]),
    ]:
        for key in keys:
            await col.create_index(key, unique=True)
    await db.meetings.create_index([("hostUid", 1), ("createdAt", -1)])
    await people.create_index([("userId", 1), ("joinedAt", -1)])
    await people.create_index(["meetingId", "userId"])
    await people.create_index(["meetingId", "sid"], unique=True)
    await db.messages.create_index(["meetingId", "createdAt", "_id"])
    await db.messages.create_index(["meetingId", "senderId", "clientId"], unique=True)
    await db.agent_sessions.create_index([("meetingId", 1), ("startedAt", -1)])
    await db.usage_events.create_index([("uid", 1), ("at", -1)])
    await db.admin_audit.create_index([("at", -1)])
    await db.usage_meta.update_one(
        {"_id": "start"}, {"$setOnInsert": {"at": now()}}, upsert=True
    )
    for col in (db.tickets, db.events, db.limits):
        await col.create_index("expires", expireAfterSeconds=0)
