from datetime import timedelta

from livekit import api

from app.core.config import cfg


def livekit():
    return api.LiveKitAPI(
        cfg.livekit_internal_url, cfg.livekit_api_key, cfg.livekit_api_secret
    )


def connection(m: dict, u: dict):
    token = (
        api.AccessToken(cfg.livekit_api_key, cfg.livekit_api_secret)
        .with_identity("u:" + u["firebaseUid"])
        .with_name(u["displayName"])
        .with_ttl(timedelta(minutes=5))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=m["roomName"],
                can_publish_data=False,
                can_publish_sources=[
                    "camera",
                    "microphone",
                    "screen_share",
                    "screen_share_audio",
                ],
            )
        )
    )
    return {
        **{
            k: v
            for k, v in m.items()
            if k not in {"agentSessionId", "agentUpdatedAt", "activatedAt", "roomSid"}
        },
        "role": "host" if u["firebaseUid"] == m["hostUid"] else "participant",
        "livekitUrl": cfg.livekit_public_url,
        "livekitToken": token.to_jwt(),
    }


async def disconnect_user(room: str, uid: str, sid: str | None):
    identity = "u:" + uid
    async with livekit() as lk:
        try:
            who = api.RoomParticipantIdentity(room=room, identity=identity)
            if sid and (await lk.room.get_participant(who)).sid != sid:
                return
            await lk.room.remove_participant(who)
        except api.TwirpError as exc:
            # A browser can finish disconnecting before its leave request arrives.
            if exc.code != "not_found":
                raise


async def current(room: str):
    async with livekit() as lk:
        return (
            await lk.room.list_participants(api.ListParticipantsRequest(room=room))
        ).participants
