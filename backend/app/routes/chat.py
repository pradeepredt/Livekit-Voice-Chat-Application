import json
import secrets
from datetime import timedelta

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from app.core.config import cfg, now
from app.core.database import db, public
from app.core.security import User, limit, member
from app.schemas.requests import Message
from app.services.chat_service import send
from app.websocket.manager import broadcast, rooms

router = APIRouter()


@router.post("/meetings/{mid}/ws-ticket")
async def issue(mid: str, u: User):
    await member(mid, u["firebaseUid"], active=True)
    await limit("ticket:" + u["firebaseUid"], 25)
    ticket = secrets.token_urlsafe(32)
    await db.tickets.insert_one(
        {
            "_id": ticket,
            "uid": u["firebaseUid"],
            "mid": mid,
            "expires": now() + timedelta(seconds=30),
        }
    )
    return {"ticket": ticket}


@router.get("/meetings/{mid}/messages")
async def messages(
    mid: str,
    u: User,
    before: str | None = None,
    after: str | None = None,
    size: int = Query(50, ge=1, le=100),
):
    await member(mid, u["firebaseUid"])
    query: dict = {"meetingId": mid}
    cursor = before or after
    if cursor:
        msg = await db.messages.find_one({"meetingId": mid, "messageId": cursor})
        if not msg or not isinstance(msg["_id"], ObjectId):
            raise HTTPException(400, "Invalid message cursor")
        op = "$lt" if before else "$gt"
        query["$or"] = [
            {"createdAt": {op: msg["createdAt"]}},
            {"createdAt": msg["createdAt"], "_id": {op: msg["_id"]}},
        ]
    order = 1 if after else -1
    results = (
        await db.messages.find(query, public)
        .sort([("createdAt", order), ("_id", order)])
        .limit(size)
        .to_list()
    )
    return results if after else results[::-1]


@router.post("/meetings/{mid}/messages")
async def post(mid: str, u: User, form: Message):
    return await send(mid, u, form)


@router.websocket("/ws/meetings/{mid}")
async def socket(ws: WebSocket, mid: str, ticket: str):
    if ws.headers.get("origin") != cfg.frontend_url:
        return await ws.close(1008)
    record = await db.tickets.find_one_and_delete(
        {"_id": ticket, "mid": mid, "expires": {"$gt": now()}}
    )
    if not record:
        return await ws.close(1008)
    u = await db.users.find_one({"firebaseUid": record["uid"]}, public)
    try:
        m = await member(mid, record["uid"], active=True)
    except HTTPException:
        return await ws.close(1008)
    if not u:
        return await ws.close(1008)
    await ws.accept()
    rooms[mid].add(ws)
    try:
        await ws.send_json(
            {"type": "agent.status", "data": {"status": m["agentState"]}}
        )
        while True:
            data = {}
            try:
                event = await ws.receive_json()
                if not isinstance(event, dict):
                    raise ValueError()
                if event.get("type") == "chat.typing":
                    await limit("typing:" + record["uid"], 60)
                    await broadcast(
                        mid,
                        "chat.typing",
                        {"name": u["displayName"], "uid": record["uid"]},
                    )
                    continue
                if event.get("type") != "chat.send":
                    raise ValueError()
                data = event.get("data", {})
                saved = await send(mid, u, Message.model_validate(data))
                await ws.send_json(
                    {"type": "chat.ack", "data": jsonable_encoder(saved)}
                )
            except (
                ValueError,
                ValidationError,
                json.JSONDecodeError,
                HTTPException,
                PyMongoError,
            ) as exc:
                reason = (
                    exc.detail
                    if isinstance(exc, HTTPException)
                    else "Message not saved. Please retry."
                )
                await ws.send_json(
                    {
                        "type": "error",
                        "data": {
                            "message": reason,
                            "clientId": data.get("clientId")
                            if isinstance(data, dict)
                            else None,
                        },
                    }
                )
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        rooms[mid].discard(ws)
        if not rooms[mid]:
            del rooms[mid]
