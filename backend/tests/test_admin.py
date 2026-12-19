from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent.providers import nvidia_nim
from agent.voice.meter import AudioMeter
from app.core import tracing
from app.core.config import cfg, now
from app.core.security import user
from app.main import app
from app.routes import admin
from app.services import usage


def test_admin_grants_are_exact_and_server_side(monkeypatch):
    monkeypatch.setattr(cfg,"super_admin_uids","root-123, root-2")
    def profile():
        return {"firebaseUid":"root","isAdmin":True}
    app.dependency_overrides[user]=profile
    try:
        client=TestClient(app)
        for path in ("users","usage","traces"):
            assert client.get("/api/v1/admin/"+path).status_code==403
        change={"uid":"root-2","disabled":True,"reason":"test"}
        assert client.post("/api/v1/admin/account",json=change).status_code==403
        app.dependency_overrides[user]=lambda: {"firebaseUid":"root-123"}
        assert client.post("/api/v1/admin/account",json=change).status_code==403
        assert client.post("/api/v1/internal/m/s/usage",json={}).status_code==403
    finally:
        app.dependency_overrides.pop(user)


def test_attendance_clips_and_unions_reconnections():
    start=now()
    def row(mid,left,right):
        return {"meetingId":mid,"joinedAt":start+timedelta(seconds=left),
                "leftAt":start+timedelta(seconds=right) if right else None}
    rows=[row("a",-2,5),row("a",3,8),row("a",9,None),row("b",1,2),row("c",10,11)]
    assert admin.attendance(rows,start,start+timedelta(seconds=10))==(2,10)


@pytest.mark.asyncio
async def test_audio_retry_does_not_change_event_identity():
    payloads=[]
    async def post(path,json,timeout):
        payloads.append(json)
        if len(payloads)==1:
            raise TimeoutError
        return Mock()
    meter=AudioMeter(SimpleNamespace(post=post))
    with meter.measure("u:a","stt") as count:
        count(SimpleNamespace(samples_per_channel=8000,sample_rate=16000))
    await meter.flush()
    assert len(payloads)==2 and payloads[0]==payloads[1]
    assert payloads[0]["milliseconds"]==500
    assert "text" not in payloads[0]


@pytest.mark.asyncio
async def test_stream_usage_only_chunk_and_attribution(monkeypatch):
    class Reply:
        async def __aenter__(self):
            return self
        async def __aexit__(self,*args):
            pass
        async def __aiter__(self):
            yield SimpleNamespace(usage=None,choices=[SimpleNamespace(delta="delta")])
            yield SimpleNamespace(usage=SimpleNamespace(prompt_tokens=13,completion_tokens=4),choices=[])
    stored=[]
    async def save(event):
        stored.append(event)
    tasks=[]
    monkeypatch.setattr(usage,"spawn",tasks.append)
    monkeypatch.setattr(usage,"persist",save)
    monkeypatch.setattr(cfg,"nvidia_api_key","fake")
    monkeypatch.setattr(nvidia_nim,"client",SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(return_value=Reply())))))
    with usage.attribution("m","speaker","voice"):
        assert [x async for x in nvidia_nim.stream([],False)]==["delta"]
        usage.record("tool",success=False)
    for task in tasks:
        await task
    assert all(e["uid"]=="speaker" for e in stored)
    stats=admin.summarize(stored+[{"kind":"llm","inputTokens":None}])
    assert (stats["inputTokens"],stats["outputTokens"],stats["unknownTokens"],stats["toolFailures"])==(13,4,1,1)


def test_trace_metadata_and_propagation(monkeypatch):
    provider=TracerProvider()
    exporter=InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing,"provider",provider)
    with tracing.stage("agent.turn"):
        parent=tracing.carrier()
        tid=tracing.trace_id()
    with pytest.raises(ValueError),tracing.stage("tool.search_web",parent=parent):
        assert tracing.trace_id()==tid
        raise ValueError("private provider body")
    spans=exporter.get_finished_spans()
    assert spans[1].parent.span_id==spans[0].context.span_id
    assert "private provider body" not in spans[1].to_json()
    marker=str(uuid4())
    TestClient(app).get("/api/v1/meetings/"+marker+"?ticket="+marker)
    assert marker not in exporter.get_finished_spans()[-1].to_json()
