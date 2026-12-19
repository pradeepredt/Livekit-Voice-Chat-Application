import asyncio
import re
from datetime import timedelta
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Query
from firebase_admin import auth
from pydantic import AwareDatetime, Field

from app.core.config import cfg, now
from app.core.database import db, people
from app.core.security import Admin, init_firebase, is_admin, limit
from app.schemas.requests import Input

router = APIRouter(prefix="/admin")


async def audit(actor, action, **fields):
    await db.admin_audit.insert_one(
        {"actor": actor["firebaseUid"], "action": action, "at": now(), **fields}
    )


@router.get("/users")
async def directory(
    actor: Admin,
    q: str = Query("", max_length=100),
    skip: int = Query(0, ge=0, le=100000),
):
    match = {"$regex": re.escape(q.strip()), "$options": "i"}
    query = (
        {"$or": [{k: match} for k in ("displayName", "email", "firebaseUid")]}
        if q.strip()
        else {}
    )
    rows = (
        await db.users.find(
            query,
            {
                "_id": 0,
                "firebaseUid": 1,
                "displayName": 1,
                "email": 1,
                "lastLoginAt": 1,
            },
        )
        .sort("firebaseUid", 1)
        .skip(skip)
        .limit(21)
        .to_list()
    )
    return {"users": rows[:20], "more": len(rows) > 20}


def check_range(start, end):
    if start >= end or end - start > timedelta(days=367):
        raise HTTPException(422, "Choose a range of up to one year.")


def attendance(rows, start, end):
    intervals = {}
    for row in rows:
        left, right = max(start, row["joinedAt"]), min(end, row.get("leftAt") or end)
        if right > left:
            intervals.setdefault(row["meetingId"], []).append((left, right))
    seconds = 0.0
    for group in intervals.values():
        until = start
        for left, right in sorted(group):
            seconds += max(0, (right - max(left, until)).total_seconds())
            until = max(until, right)
    return len(intervals), round(seconds)


def summarize(events):
    stats = {
        "sttMs": 0,
        "ttsMs": 0,
        "inputTokens": 0,
        "outputTokens": 0,
        "unknownTokens": 0,
        "llmRequests": 0,
        "toolCalls": 0,
        "toolFailures": 0,
    }
    for event in events:
        kind = event["kind"]
        if kind in ("stt", "tts"):
            stats[kind + "Ms"] += event["milliseconds"]
        elif kind == "llm":
            stats["llmRequests"] += 1
            if event.get("inputTokens") is None or event.get("outputTokens") is None:
                stats["unknownTokens"] += 1
            else:
                for key in ("inputTokens", "outputTokens"):
                    stats[key] += event[key]
        elif kind == "tool":
            stats["toolCalls"] += 1
            stats["toolFailures"] += int(not event["success"])
    return stats


async def account(uid):
    try:
        return await asyncio.to_thread(auth.get_user, uid, app=init_firebase())
    except auth.UserNotFoundError:
        raise HTTPException(404, "Firebase account no longer exists.")
    except Exception:
        raise HTTPException(503, "Firebase account status unavailable.")


@router.get("/usage")
async def usage(
    actor: Admin,
    start: AwareDatetime,
    end: AwareDatetime,
    uid: str = Query(min_length=1, max_length=128),
):
    check_range(start, end)
    end = min(end, now())
    if end <= start:
        raise HTTPException(422, "Choose a past or current period.")
    await audit(actor, "usage.read", target=uid, start=start, end=end)
    period = {"$gte": start, "$lt": end}
    rows = await people.find(
        {
            "userId": uid,
            "joinedAt": {"$lt": end, "$ne": None},
            "$or": [{"leftAt": None}, {"leftAt": {"$gt": start}}],
        },
        {"joinedAt": 1, "leftAt": 1, "meetingId": 1},
    ).to_list()
    calls, seconds = attendance(rows, start, end)
    hosted = await db.meetings.count_documents(
        {"hostUid": uid, "createdAt": period, "status": {"$ne": "creating"}}
    )
    meta = await db.usage_meta.find_one({"_id": "start"})
    totals = summarize([])
    recent = []
    async for event in db.usage_events.find(
        {"uid": uid, "at": period}, {"_id": 0}
    ).sort("at", -1):
        for key, n in summarize([event]).items():
            totals[key] += n
        if len(recent) < 30:
            recent.append(event)
    disabled = None
    try:
        disabled = (await account(uid)).disabled
    except HTTPException:
        pass
    return {
        "calls": calls,
        "seconds": seconds,
        "hosted": hosted,
        "stats": totals,
        "recent": recent,
        "since": meta["at"] if meta else None,
        "asOf": end,
        "disabled": disabled,
        "protected": is_admin(uid),
    }


class AccountChange(Input):
    uid: str = Field(min_length=1, max_length=128)
    disabled: bool = Field(strict=True)
    reason: str = Field(min_length=3, max_length=240)


@router.post("/account")
async def change_account(actor: Admin, form: AccountChange):
    if is_admin(form.uid) or form.uid == actor["firebaseUid"]:
        raise HTTPException(403, "Administrator accounts are protected.")
    await limit("account:" + actor["firebaseUid"], 10)
    if not await db.users.find_one({"firebaseUid": form.uid}):
        raise HTTPException(404)
    change = form.model_dump()
    await audit(actor, "account.requested", **change)
    try:
        await asyncio.to_thread(
            auth.update_user, form.uid, disabled=form.disabled, app=init_firebase()
        )
        if form.disabled:
            await asyncio.to_thread(
                auth.revoke_refresh_tokens, form.uid, app=init_firebase()
            )
    except Exception:
        await audit(actor, "account.failed", **change)
        raise HTTPException(
            503, "Could not complete the change. Refresh to check account status."
        )
    await audit(actor, "account.completed", **change)
    return {"disabled": form.disabled}


def safe_trace(item):
    spans = []
    for s in item["spans"]:
        tags = {
            t["key"]: t.get("value")
            for t in s.get("tags", [])
            if t["key"]
            in {
                "error",
                "http.response.status_code",
                "outcome",
                "first_audio.ms",
                "queue.ms",
                "gen_ai.usage.input_tokens",
                "gen_ai.usage.output_tokens",
                "otel.status_code",
            }
        }
        service = item["processes"][s["processID"]]["serviceName"]
        if service not in ("hellobuddy-api", "hellobuddy-agent"):
            continue
        spans.append(
            {
                "name": s["operationName"],
                "service": service,
                "start": s["startTime"],
                "duration": s["duration"],
                "tags": tags,
            }
        )
    return {"id": item["traceID"], "spans": sorted(spans, key=lambda s: s["start"])}


@router.get("/traces")
async def traces(
    actor: Admin,
    service: Literal["hellobuddy-api", "hellobuddy-agent"] = "hellobuddy-api",
    traceId: str | None = Query(None, pattern="^[a-f0-9]{32}$"),
):
    if not cfg.jaeger_query_url:
        raise HTTPException(503, "Jaeger is not configured.")
    await limit("traces:" + actor["firebaseUid"], 60)
    await audit(actor, "traces.read", service=service, traceId=traceId)
    path = cfg.jaeger_query_url.rstrip("/") + "/api/traces"
    params = {} if traceId else {"service": service, "limit": "25", "lookback": "1h"}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(
                path + ("/" + traceId if traceId else ""), params=params
            )
            if response.status_code == 404 and traceId:
                return []
            response.raise_for_status()
            return [safe_trace(item) for item in response.json()["data"] or []]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Trace service unavailable.")
