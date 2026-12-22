from fastapi import FastAPI
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from app.core.logging import configure_logging
from app.core.tracing import configure_tracing
from app.middleware.request_logging import request_logging_middleware
from app.routers import answers, documents, health, search, workspaces

configure_logging()

app = FastAPI()

app.middleware("http")(request_logging_middleware)

app.include_router(health.router)
app.include_router(workspaces.router)
app.include_router(documents.router)
app.include_router(search.router)
app.include_router(answers.router)

tracer_provider = configure_tracing("knowledgeops-api")
if tracer_provider is not None:
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=tracer_provider,
        exclude_spans=["send", "receive"],
    )