import asyncio
import os
from types import SimpleNamespace

import pytest

from agent import assistant
from agent.voice.turn_manager import dismiss, spoken
from app.core.config import cfg


def test_voice_controls():
    assert dismiss("Goodbye Buddy!")
    assert dismiss("Buddy, stop listening.")
    assert not dismiss("Please listen Buddy")
    assert spoken("**hi** https://example.com").strip() == "hi"


@pytest.mark.asyncio
async def test_search_and_isolation(monkeypatch):
    async def stream(messages, tools):
        if tools:
            function = SimpleNamespace(
                name="search_web", arguments='{"query":"public release"}'
            )
            yield SimpleNamespace(
                tool_calls=[
                    SimpleNamespace(index=0, id="test-call", function=function)
                ],
                content=None,
            )
        else:
            assert messages[-1]["role"] == "tool"
            yield SimpleNamespace(tool_calls=None, content="one")
            yield SimpleNamespace(tool_calls=None, content=" two")

    async def search(query, n):
        return [{"title": "Title", "url": "https://example.com", "content": "Snippet"}]

    async def allow(*args):
        return None

    monkeypatch.setattr(assistant, "limit", allow)
    monkeypatch.setattr(assistant, "stream", stream)
    monkeypatch.setattr(assistant, "search_web", search)
    sources = []
    assert [s async for s in assistant.answer("a", "Alex", "check", sources)] == [
        "one",
        " two",
    ]
    assert sources == [{"url": "https://example.com", "title": "Title"}]
    assert len(assistant.memory["a"]) == 2 and not assistant.memory.get("b")
    assistant.forget("a")
    assert "a" not in assistant.memory


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "true", reason="needs isolated LiveKit"
)
async def test_worker_registration():
    from livekit.agents import AgentServer

    from agent.worker import accept, entry

    assert cfg.livekit_url.startswith(("ws://127.0.0.1:", "ws://localhost:"))
    worker = AgentServer(
        num_idle_processes=0,
        port=0,
        host="127.0.0.1",
        ws_url=cfg.livekit_url,
        api_key=cfg.livekit_api_key,
        api_secret=cfg.livekit_api_secret,
    )
    worker.rtc_session(entry, agent_name="test-hello-registration", on_request=accept)
    task = asyncio.create_task(worker.run(devmode=True))
    try:
        async with asyncio.timeout(25):
            while worker.id == "unregistered":
                if task.done():
                    await task
                    pytest.fail("worker stopped before registration")
                await asyncio.sleep(0.1)
    finally:
        await worker.aclose()
        await task
