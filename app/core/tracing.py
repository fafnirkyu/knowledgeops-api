import os
import sys
from typing import TextIO

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)


def configure_tracing(
    service_name: str,
    *,
    console_output: TextIO = sys.stdout,
) -> TracerProvider | None:
    if os.getenv("KNOWLEDGEOPS_TRACING_ENABLED") != "1":
        return None

    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name}),
    )
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")

    if endpoint:
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)),
        )
    else:
        provider.add_span_processor(
            SimpleSpanProcessor(ConsoleSpanExporter()),
        )

    trace.set_tracer_provider(provider)
    return provider