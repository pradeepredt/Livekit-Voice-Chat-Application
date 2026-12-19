import asyncio
import logging
from contextlib import contextmanager
from uuid import uuid4

from app.core.config import now
from app.core.tracing import trace_id


class AudioMeter:
    """Report frame duration without putting HTTP waits on the media loop."""

    def __init__(self, client):
        self.client = client
        self.pending: set[asyncio.Task] = set()

    @contextmanager
    def measure(self, identity, kind):
        seconds = 0.0

        def send():
            nonlocal seconds
            if not seconds or not identity:
                return
            payload = {
                "eventId": str(uuid4()),
                "identity": identity,
                "kind": kind,
                "milliseconds": round(seconds * 1000),
                "at": now().isoformat(),
                "traceId": trace_id(),
            }
            seconds = 0.0
            task = asyncio.create_task(self.deliver(payload))
            self.pending.add(task)
            task.add_done_callback(self.pending.discard)

        def count(frame):
            nonlocal seconds
            seconds += frame.samples_per_channel / frame.sample_rate
            if seconds >= 15:
                send()

        try:
            yield count
        finally:
            send()

    async def deliver(self, payload):
        for attempt in range(3):
            try:
                response = await self.client.post("usage", json=payload, timeout=2)
                response.raise_for_status()
                return
            except Exception:
                await asyncio.sleep(0.25 * (attempt + 1))
        logging.getLogger(__name__).error("audio_usage_delivery_failed")

    async def flush(self):
        if self.pending:
            _, unfinished = await asyncio.wait(self.pending, timeout=4)
            for task in unfinished:
                task.cancel()
            if unfinished:
                logging.getLogger(__name__).warning("audio_usage_flush_timeout")
                await asyncio.gather(*unfinished, return_exceptions=True)
