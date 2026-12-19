import asyncio
import secrets
from datetime import timedelta
from typing import Annotated

import firebase_admin
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, credentials
from pymongo import ReturnDocument

from app.core.config import cfg, now
from app.core.database import db, people, public


def init_firebase():
    try:
        return firebase_admin.get_app()
    except ValueError:
        cred = (
            credentials.Certificate(cfg.google_application_credentials)
            if cfg.google_application_credentials
            else None
        )
        return firebase_admin.initialize_app(
            cred,
            {"projectId": cfg.firebase_project_id} if cfg.firebase_project_id else None,
        )


async def user(token: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    try:
        data = await asyncio.to_thread(
            auth.verify_id_token,
            token.credentials,
            app=init_firebase(),
            check_revoked=True,
        )
    except Exception:
        raise HTTPException(401, "Sign in again to continue.")
    uid = data["uid"]
    return await db.users.find_one_and_update(
        {"firebaseUid": uid},
        {
            "$set": {
                "email": data.get("email", ""),
                "authProvider": data.get("firebase", {}).get("sign_in_provider"),
                "emailVerified": data.get("email_verified", False),
                "photoURL": data.get("picture"),
                "updatedAt": now(),
            },
            "$setOnInsert": {
                "createdAt": now(),
                "displayName": data.get("name")
                or data.get("email", "Participant").split("@")[0],
            },
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
        projection=public,
    )


User = Annotated[dict, Depends(user)]


def is_admin(uid: str) -> bool:
    return bool(uid) and uid in {s.strip() for s in cfg.super_admin_uids.split(",")}


def require_admin(u: User):
    if not is_admin(u["firebaseUid"]):
        raise HTTPException(403, "Super admin access required.")
    return u


Admin = Annotated[dict, Depends(require_admin)]


async def member(mid: str, uid: str, *, active: bool = False, host: bool = False):
    m = await db.meetings.find_one({"meetingId": mid}, public)
    if not m or (
        m["hostUid"] != uid
        and (
            host
            or not await people.find_one(
                {"meetingId": mid, "userId": uid, "joinedAt": {"$ne": None}}
            )
        )
    ):
        raise HTTPException(403, "You don’t have access to this meeting.")
    if active and m["status"] != "active":
        raise HTTPException(409, "This meeting has ended.")
    return m


async def limit(key: str, count: int, seconds: int = 60):
    bucket = int(now().timestamp()) // seconds
    hit = await db.limits.find_one_and_update(
        {"_id": f"{key}:{bucket}"},
        {
            "$inc": {"hits": 1},
            "$setOnInsert": {"expires": now() + timedelta(seconds=seconds * 2)},
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    if hit and hit["hits"] > count:
        raise HTTPException(429, "Too many requests. Please wait a moment.")


def internal(authorization: Annotated[str, Header()] = ""):
    if not cfg.internal_service_token or not secrets.compare_digest(
        authorization, "Bearer " + cfg.internal_service_token
    ):
        raise HTTPException(403)
