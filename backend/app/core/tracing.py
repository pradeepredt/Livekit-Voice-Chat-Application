"""Metadata-only OTLP traces shared by the API and LiveKit job processes."""

import asyncio
import base64
import secrets
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from app.core.config import cfg

provider: TracerProvider | None = None
propagation = TraceContextTextMapPropagator()
SCOPE = "hellobuddy"


class AppSpans(BatchSpanProcessor):
    # The SDK and plugins can attach user content, exceptions and raw request URLs.
    # Only export our own explicitly named and annotated pipeline stages.
    def on_end(self, span):
        if span.instrumentation_scope and span.instrumentation_scope.name == SCOPE:
            super().on_end(span)


def configure(service: str):
    global provider
    if provider is not None:
        return provider
    provider = TracerProvider(resource=Resource({"service.name": service}))
    if cfg.trace_endpoint:
        provider.add_span_processor(
            AppSpans(OTLPSpanExporter(endpoint=cfg.trace_endpoint, timeout=4))
        )
    if cfg.langfuse_public_key and cfg.langfuse_secret_key:
        base = cfg.langfuse_base_url.rstrip("/")
        if not base.startswith(("https://", "http://localhost:", "http://127.0.0.1:")):
            raise RuntimeError("Use HTTPS for remote Langfuse projects")
        auth = base64.b64encode(
            f"{cfg.langfuse_public_key}:{cfg.langfuse_secret_key}".encode()
        ).decode()
        exporter = OTLPSpanExporter(
            endpoint=base + "/api/public/otel/v1/traces",
            headers={
                "Authorization": "Basic " + auth,
                "x-langfuse-ingestion-version": "4",
            },
            timeout=4,
        )
        provider.add_span_processor(AppSpans(exporter))
    return provider


def carrier() -> dict[str, str]:
    data: dict[str, str] = {}
    propagation.inject(data)
    return data


def trace_id():
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


@contextmanager
def stage(name: str, *, parent=None, kind=trace.SpanKind.INTERNAL, attrs=None):
    tracer = provider.get_tracer(SCOPE) if provider else trace.NoOpTracer()
    ctx = propagation.extract(parent, context=Context()) if parent is not None else None
    with tracer.start_as_current_span(
        name,
        context=ctx,
        kind=kind,
        attributes=attrs,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except asyncio.CancelledError:
            span.set_attribute("outcome", "cancelled")
            raise
        except BaseException:
            span.set_status(trace.StatusCode.ERROR)
            raise


class TraceHTTP:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in (
            "/api/v1/ready",
            "/api/v1/health",
        ):
            return await self.app(scope, receive, send)
        parent = {}
        if scope["path"].startswith("/api/v1/internal/") and cfg.internal_service_token:
            headers = dict(scope["headers"])
            if secrets.compare_digest(
                headers.get(b"authorization", b""),
                b"Bearer " + cfg.internal_service_token.encode(),
            ):
                parent["traceparent"] = headers.get(b"traceparent", b"").decode(
                    "ascii", "ignore"
                )
        with stage("HTTP", parent=parent, kind=trace.SpanKind.SERVER) as span:

            async def respond(message):
                if message["type"] == "http.response.start":
                    status = message["status"]
                    span.set_attribute("http.response.status_code", status)
                    if status >= 400:
                        span.set_status(trace.StatusCode.ERROR)
                await send(message)

            try:
                await self.app(scope, receive, respond)
            finally:
                path = getattr(scope.get("route"), "path", "unmatched")
                method = (
                    scope["method"]
                    if scope["method"] in ("GET", "POST", "PATCH", "OPTIONS")
                    else "OTHER"
                )
                span.update_name(f"{method} {path}")
                span.set_attribute("http.route", path)
