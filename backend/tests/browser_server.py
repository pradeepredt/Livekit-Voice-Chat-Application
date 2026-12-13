"""Loopback-only test fixture. The application image excludes tests."""

import os

from fastapi import Header, HTTPException

from app.core.config import cfg
from app.core.database import db
from app.core.security import user
from app.main import app

if os.getenv("RUN_INTEGRATION") != "true" or not cfg.mongodb_database.startswith(
    "test_"
):
    raise RuntimeError("This test needs an isolated test database")


cfg.google_application_credentials = ""


async def test_user(authorization: str = Header()):
    name = authorization.removeprefix("Bearer ")
    if name not in ("Alex", "Sara"):
        raise HTTPException(401)
    profile = {
        "displayName": name,
        "firebaseUid": name,
        "emailVerified": True,
        "email": name + "@example.test",
    }
    await db.users.update_one({"firebaseUid": name}, {"$set": profile}, upsert=True)
    return profile


app.dependency_overrides[user] = test_user
