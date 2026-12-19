import asyncio
import re
from uuid import uuid4

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.core.config import now
from app.core.database import db, public
from app.core.security import limit, member
from app.core.tracing import stage
from app.schemas.requests import Message
from app.services.usage import attribution
from app.websocket.manager import broadcast, spawn

mention = re.compile(r"(?<![\w@])@hellobuddy(?!\w)", re.IGNORECASE)


async def store(
    mid: str,
    text: str,
    client_id: str,
    u: dict | None = None,
    reply_to: str | None = None,
    sources: list | None = None,
):
    sender = u["firebaseUid"] if u else "agent:hellobuddy"
    key = {"meetingId": mid, "senderId": sender, "clientId": client_id}
    if existing := await db.messages.find_one(key, public):
        return existing
    invoke = bool(u and mention.search(text))
    if invoke:
        await limit("mention:" + sender, 10)
    if not await db.meetings.find_one({"meetingId": mid, "status": "active"}):
        raise HTTPException(409, "This meeting has ended.")
    msg = dict(
        **key,
        messageId=str(uuid4()),
        senderName=u["displayName"] if u else "HelloBuddy",
        senderType="user" if u else "assistant",
        photoURL=u.get("photoURL") if u else None,
        messageType="text",
        content=text,
        createdAt=now(),
        mentions=["hellobuddy"] if invoke else [],
        replyTo=reply_to,
        sources=sources or [],
    )
    try:
        await db.messages.insert_one(msg.copy())
    except DuplicateKeyError:
        return await db.messages.find_one(key, public)
    await broadcast(mid, "chat.message", msg)
    update: dict = {"$inc": {"messageCount": 1}}
    if invoke:
        update["$set"] = {"agentUsed": True}
        spawn(reply(mid, msg))
    await db.meetings.update_one({"meetingId": mid}, update)
    return msg


async def send(mid: str, u: dict, form: Message):
    await member(mid, u["firebaseUid"], active=True)
    await limit("chat:" + u["firebaseUid"], 90)
    return await store(mid, form.content, form.clientId, u)


async def reply(mid: str, msg: dict):
    from agent.assistant import answer

    await broadcast(mid, "agent.typing", {"active": True})
    try:
        links = []
        with attribution(mid, msg["senderId"], "chat"), stage("assistant.chat"):
            async with asyncio.timeout(55):
                text = "".join(
                    [
                        s
                        async for s in answer(
                            mid, msg["senderName"], msg["content"], links
                        )
                    ]
                )
        if not text.strip():
            raise ValueError()
        await store(
            mid,
            text,
            "reply-" + msg["messageId"],
            reply_to=msg["messageId"],
            sources=links,
        )
    except Exception:
        await broadcast(
            mid,
            "agent.error",
            {"message": "HelloBuddy is temporarily unavailable. Please retry."},
        )
    finally:
        await broadcast(mid, "agent.typing", {"active": False})
