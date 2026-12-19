import asyncio
import json
import logging

import httpx
from livekit import rtc
from livekit.agents import AgentServer, AutoSubscribe, JobContext, JobRequest, cli
from livekit.agents.telemetry import set_tracer_provider

from agent.voice.participant_audio import listen
from agent.voice.turn_manager import Turns
from app.core.config import cfg
from app.core.tracing import configure, stage

server = AgentServer(
    num_idle_processes=1,
    ws_url=cfg.livekit_url,
    api_key=cfg.livekit_api_key,
    api_secret=cfg.livekit_api_secret,
)


async def accept(req: JobRequest):
    sid = json.loads(req.job.metadata)["sid"]
    await req.accept(name="HelloBuddy", identity="buddy:" + sid)


@server.rtc_session(agent_name=cfg.livekit_agent_name, on_request=accept)
async def entry(ctx: JobContext):
    meta = json.loads(ctx.job.metadata)
    telemetry = configure("hellobuddy-agent")
    set_tracer_provider(telemetry, allow_pii=False)

    async def flush():
        await asyncio.to_thread(telemetry.force_flush, 3000)

    ctx.add_shutdown_callback(flush)
    base = cfg.backend_url + "/api/v1/internal/" + meta["mid"] + "/" + meta["sid"] + "/"
    async with httpx.AsyncClient(
        base_url=base,
        headers={"Authorization": "Bearer " + cfg.internal_service_token},
        timeout=30,
    ) as client:
        turns = Turns(client)
        jobs: dict[str, asyncio.Task] = {}

        def start(key, coro):
            def complete(task):
                if not task.cancelled() and task.exception():
                    logging.getLogger(__name__).warning(
                        "voice_task_failed_%s", type(task.exception()).__name__
                    )
                    turns.failed = True
                    turns.done.set()

            jobs[key] = asyncio.create_task(coro)
            jobs[key].add_done_callback(complete)

        def subscribe(pub, p):
            if (
                p.identity.startswith("u:")
                and pub.source == rtc.TrackSource.SOURCE_MICROPHONE
            ):
                pub.set_subscribed(True)

        @ctx.room.on("track_subscribed")
        def subscribed(track, pub, p):
            if (
                p.identity.startswith("u:")
                and pub.source == rtc.TrackSource.SOURCE_MICROPHONE
            ):
                if pub.sid in jobs:
                    jobs[pub.sid].cancel()
                start(pub.sid, listen(track, p.identity, turns))

        @ctx.room.on("track_unsubscribed")
        def unsubscribed(track, pub, p):
            if task := jobs.pop(pub.sid, None):
                task.cancel()

        ctx.room.on("track_published", subscribe)
        ctx.room.on("disconnected", lambda *_: turns.done.set())
        try:
            with stage("agent.join", parent=meta.get("trace", {})):
                await turns.report("joining")
                await ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
            for p in ctx.room.remote_participants.values():
                for pub in p.track_publications.values():
                    subscribe(pub, p)
            track = rtc.LocalAudioTrack.create_audio_track("Buddy voice", turns.audio)
            await ctx.room.local_participant.publish_track(
                track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
            )
            start("pipeline", turns.run())
            start("heartbeat", turns.heartbeat())
            await turns.done.wait()
        except Exception as e:
            logging.getLogger(__name__).warning(
                "voice_session_failed_%s", type(e).__name__
            )
            turns.failed = True
        finally:
            tasks = list(jobs.values())
            for job in tasks:
                job.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await turns.meter.flush()
            await turns.tts.aclose()
            await turns.audio.aclose()
            await ctx.room.disconnect()
            try:
                await turns.report("error" if turns.failed else "inactive")
            finally:
                ctx.shutdown()


if __name__ == "__main__":
    cli.run_app(server)
