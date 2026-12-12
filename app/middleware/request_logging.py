from time import perf_counter
from uuid import uuid4

import structlog
from fastapi import Request, Response
from starlette.middleware.base import RequestResponseEndpoint


logger = structlog.get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


async def request_logging_middleware(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    structlog.contextvars.clear_contextvars()

    request_id = (
        request.headers.get(REQUEST_ID_HEADER)
        or str(uuid4())
    )

    structlog.contextvars.bind_contextvars(
        request_id=request_id,
    )

    started_at = perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round(
            (perf_counter() - started_at) * 1000,
            2,
        )

        logger.exception(
            "request_failed",
            method=request.method,
            path=request.url.path,
            status_code=500,
            duration_ms=duration_ms,
        )
        raise
    else:
        duration_ms = round(
            (perf_counter() - started_at) * 1000,
            2,
        )

        response.headers[REQUEST_ID_HEADER] = request_id

        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )

        return response
    finally:
        structlog.contextvars.clear_contextvars()