import asyncio
from collections import defaultdict

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

rooms: dict[str, set[WebSocket]] = defaultdict(set)
tasks: set[asyncio.Task] = set()


def spawn(coro):
    task = asyncio.create_task(coro)
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task


async def broadcast(mid: str, event: str, data: dict):
    payload = jsonable_encoder({"type": event, "data": data})

    async def send(ws: WebSocket):
        try:
            await asyncio.wait_for(ws.send_json(payload), 3)
            if event == "meeting.ended":
                await ws.close(1000)
        except Exception:
            rooms[mid].discard(ws)

    await asyncio.gather(*(send(s) for s in list(rooms.get(mid, ()))))
