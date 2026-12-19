from fastapi import APIRouter

from app.core.config import now
from app.core.database import db
from app.core.security import User, is_admin
from app.schemas.requests import Profile

router = APIRouter(prefix="/users")


@router.post("/sync")
async def sync(u: User):
    await db.users.update_one(
        {"firebaseUid": u["firebaseUid"]}, {"$set": {"lastLoginAt": now()}}
    )
    return u | {"isAdmin": is_admin(u["firebaseUid"])}


@router.get("/me")
async def me(u: User):
    return u


@router.patch("/me")
async def update(u: User, form: Profile):
    await db.users.update_one(
        {"firebaseUid": u["firebaseUid"]}, {"$set": form.model_dump()}
    )
    return u | form.model_dump()
