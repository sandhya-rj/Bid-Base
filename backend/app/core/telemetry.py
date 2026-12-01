"""OpenTelemetry tracing setup for Bid Base FastAPI."""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from app.core.config import get_settings

_INSTRUMENTED_FLAG = "_bidbase_otel_instrumented"


def setup_telemetry(app: FastAPI) -> None:
    """Configure OpenTelemetry TracerProvider and instrument FastAPI idempotently."""
    if getattr(app.state, _INSTRUMENTED_FLAG, False):
        return

    settings = get_settings()
    if not isinstance(trace.get_tracer_provider(), TracerProvider):
        resource = Resource.create({"service.name": settings.OTEL_SERVICE_NAME})
        trace.set_tracer_provider(TracerProvider(resource=resource))

    FastAPIInstrumentor.instrument_app(app)
    setattr(app.state, _INSTRUMENTED_FLAG, True)
