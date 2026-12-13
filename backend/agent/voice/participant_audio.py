import asyncio

from livekit import rtc
from livekit.agents import stt
from livekit.plugins import deepgram

from agent.voice.turn_manager import Turns
from app.core.config import cfg


async def listen(track: rtc.Track, identity: str, turns: Turns):
    recognizer = deepgram.STTv2(
        model=cfg.deepgram_stt_model, api_key=cfg.deepgram_api_key, sample_rate=16000
    )
    frames = rtc.AudioStream(track, sample_rate=16000, num_channels=1)
    try:
        async with recognizer.stream() as stream:

            async def feed():
                async for item in frames:
                    stream.push_frame(item.frame)
                stream.end_input()

            async with asyncio.TaskGroup() as group:
                group.create_task(feed())
                async for event in stream:
                    if event.type == stt.SpeechEventType.START_OF_SPEECH:
                        turns.interrupt()
                    elif (
                        event.type == stt.SpeechEventType.FINAL_TRANSCRIPT
                        and event.alternatives
                    ):
                        turns.submit(identity, event.alternatives[0].text)
    finally:
        await frames.aclose()
        await recognizer.aclose()
