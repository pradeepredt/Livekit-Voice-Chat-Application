import asyncio
import json
import logging
import re
import time

from livekit import rtc
from livekit.plugins import deepgram

from agent.voice.meter import AudioMeter
from app.core.config import cfg
from app.core.tracing import carrier, stage


def dismiss(text: str):
    return bool(
        re.search(
            r"\b(?:goodbye buddy|buddy stop listening)\b",
            re.sub(r"[^a-z]+", " ", text.lower()),
        )
    )


def spoken(text: str):
    return re.sub(r"https?://\S+|[*_#>`\[\]]", "", text)


class Turns:
    def __init__(self, client):
        self.client = client
        self.meter = AudioMeter(client)
        self.audio = rtc.AudioSource(24000, 1, queue_size_ms=200)
        self.tts = deepgram.TTS(
            model=cfg.deepgram_tts_model,
            api_key=cfg.deepgram_api_key,
            sample_rate=24000,
        )
        self.queue: asyncio.Queue[tuple[str, str, float]] = asyncio.Queue()
        self.queue.put_nowait(
            ("", "Hi! I'm HelloBuddy. How can I help?", time.monotonic())
        )
        self.current: asyncio.Task | None = None
        self.done = asyncio.Event()
        self.failed = False
        self.status = "joining"
        self.recent: dict[str, tuple[str, float]] = {}
        self.last = time.monotonic()

    async def report(self, state):
        self.status = state
        r = await self.client.post("status", json={"status": state}, headers=carrier())
        r.raise_for_status()

    def interrupt(self):
        self.last = time.monotonic()
        if self.current and not self.current.done():
            self.current.cancel()
            self.audio.clear_queue()

    def submit(self, identity, text):
        if not text.strip():
            return
        if dismiss(text):
            self.interrupt()
            self.done.set()
            return
        prev, at = self.recent.get(identity, ("", 0))
        self.last = time.monotonic()
        if prev == text and self.last - at < 1.5:
            return
        self.recent[identity] = (text, self.last)
        self.queue.put_nowait((identity, text, self.last))

    async def feed(self, stream, identity, text):
        if not identity:
            stream.push_text(text)
        else:
            await self.report("thinking")
            async with self.client.stream(
                "POST",
                "turn",
                json={"identity": identity, "text": text},
                headers=carrier(),
            ) as response:
                response.raise_for_status()
                pending = ""
                async for line in response.aiter_lines():
                    item = json.loads(line)
                    if item.get("error"):
                        raise RuntimeError("AI unavailable")
                    pending += item["text"]
                    if re.search(r"[.!?]\s*$", pending) or (
                        len(pending) > 100 and pending.endswith(" ")
                    ):
                        stream.push_text(spoken(pending))
                        stream.flush()
                        pending = ""
                if pending.strip():
                    stream.push_text(spoken(pending))
        stream.end_input()

    async def speak(self, identity, text, at):
        with stage("agent.turn" if identity else "agent.greeting", parent={}) as span:
            span.set_attribute("queue.ms", int((time.monotonic() - at) * 1000))
            with self.meter.measure(identity, "tts") as count:
                await self.play(identity, text, at, count)

    async def play(self, identity, text, at, count):
        first = True
        async with self.tts.stream() as stream, asyncio.TaskGroup() as group:
            group.create_task(self.feed(stream, identity, text))
            with stage("tts.playback") as span:
                async for part in stream:
                    count(part.frame)
                    if first:
                        span.set_attribute(
                            "first_audio.ms", int((time.monotonic() - at) * 1000)
                        )
                        logging.getLogger(__name__).info(
                            '{"event":"first_audio_frame","ms":%d}',
                            1000 * (time.monotonic() - at),
                        )
                        first = False
                        await self.report("speaking")
                    await self.audio.capture_frame(part.frame)
        await self.audio.wait_for_playout()

    async def run(self):
        while not self.done.is_set():
            item = await self.queue.get()
            self.current = asyncio.create_task(self.speak(*item))
            try:
                await self.current
            except asyncio.CancelledError:
                task = asyncio.current_task()
                if task and task.cancelling():
                    raise
            self.last = time.monotonic()
            if not self.done.is_set():
                await self.report("listening")

    async def heartbeat(self):
        while not self.done.is_set():
            await asyncio.sleep(10)
            if time.monotonic() - self.last > cfg.agent_idle_timeout_seconds:
                self.done.set()
                return
            await self.report(self.status)
