"""Explicit opt-in network smoke tests. Run from backend with python -m tests.provider_smoke."""

import asyncio

import aiohttp
from livekit import rtc
from livekit.agents import stt
from livekit.plugins import deepgram

from agent.providers.nvidia_nim import stream
from agent.tools.tavily_search import search_web
from app.core.config import cfg


async def check():
    if cfg.nvidia_api_key:
        calls = []
        async for delta in stream(
            [
                {
                    "role": "user",
                    "content": "Call search_web to find the latest Python release.",
                }
            ],
            True,
        ):
            calls.extend(delta.tool_calls or [])
        assert any(c.function and c.function.name == "search_web" for c in calls)
        print("NIM streaming tool call passed")
    else:
        print("Skipping NIM without a key")
    if cfg.tavily_api_key:
        assert await search_web("Python language release python.org", 2)
        print("Tavily passed")
    else:
        print("Skipping Tavily without a key")
    if not cfg.deepgram_api_key:
        print("Skipping Deepgram without a key")
        return
    session = aiohttp.ClientSession()
    voice = deepgram.TTS(
        http_session=session,
        model=cfg.deepgram_tts_model,
        api_key=cfg.deepgram_api_key,
        sample_rate=16000,
    )
    ear = deepgram.STTv2(
        http_session=session,
        model=cfg.deepgram_stt_model,
        api_key=cfg.deepgram_api_key,
        sample_rate=16000,
    )
    try:
        async with asyncio.timeout(30), voice.stream() as synth, ear.stream() as speech:
            synth.push_text("The meeting starts at ten tomorrow.")
            synth.end_input()
            async for chunk in synth:
                speech.push_frame(chunk.frame)
            for _ in range(40):
                speech.push_frame(rtc.AudioFrame.create(16000, 1, 800))
            speech.end_input()
            async for event in speech:
                if (
                    event.type == stt.SpeechEventType.FINAL_TRANSCRIPT
                    and event.alternatives[0].text
                ):
                    print("Aura and Flux round trip passed")
                    return
            raise RuntimeError("No complete speech turn received")
    finally:
        await voice.aclose()
        await ear.aclose()
        await session.close()


if __name__ == "__main__":
    asyncio.run(check())
