"""Persist usage independently of trace export. Never store prompts or audio."""

import asyncio
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

from app.core.config import now
from app.core.database import db
from app.core.tracing import trace_id
from app.websocket.manager import spawn

owner: ContextVar[dict | None] = ContextVar("usage_owner", default=None)


@contextmanager
def attribution(mid: str, uid: str, channel: str):
    token = owner.set({"meetingId": mid, "uid": uid, "channel": channel})
    try:
        yield
    finally:
        owner.reset(token)


async def persist(event: dict):
    await db.usage_events.update_one(
        {"_id": event["_id"]}, {"$setOnInsert": event}, upsert=True
    )


def record(kind: str, **values):
    who = owner.get()
    if not who:
        return
    event = {
        **who,
        "_id": str(uuid4()),
        "kind": kind,
        "at": now(),
        "traceId": trace_id(),
        **values,
    }

    async def write():
        for attempt in range(3):
            try:
                await persist(event)
                return
            except Exception:
                await asyncio.sleep(0.2 * (attempt + 1))
        logging.getLogger(__name__).error("usage_write_failed")

    spawn(write())
