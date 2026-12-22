import os
import sys
from typing import Any
from uuid import UUID

import httpx
from mcp.server import MCPServer
from opentelemetry import trace
from opentelemetry.propagate import inject

server = MCPServer("KnowledgeOps")
tracer = trace.get_tracer(__name__)

api_url = os.getenv(
    "KNOWLEDGEOPS_API_URL", "http://127.0.0.1:8000"
).rstrip("/")

@server.tool()
async def search_documents(
    workspace_id: UUID, query: str, limit: int = 3
) -> dict[str, list[dict[str, Any]]]:
    """Search a KnowledgeOps workspace for ranked document passages."""
    with tracer.start_as_current_span("mcp.search_documents"):
        headers: dict[str, str] = {}
        inject(headers)

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{api_url}/workspaces/{workspace_id}/search",
                json={"query": query, "limit": limit},
                headers=headers,
            )
            response.raise_for_status()
            return {"results": response.json()}


@server.tool()
async def ask_question(
    workspace_id: UUID, query: str, limit: int = 3
) -> dict[str, Any]:
    """Ask a question about a KnowledgeOps workspace and return citations."""
    with tracer.start_as_current_span("mcp.ask_question"):
        headers: dict[str, str] = {}
        inject(headers)

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(600.0, connect=5.0)
        ) as client:
            response = await client.post(
                f"{api_url}/workspaces/{workspace_id}/answer",
                json={"query": query, "limit": limit},
                headers=headers,
            )
            response.raise_for_status()
            return response.json()


if __name__ == "__main__":
    if os.getenv("KNOWLEDGEOPS_TRACING_ENABLED") == "1":
        from app.core.tracing import configure_tracing

        configure_tracing("knowledgeops-mcp", console_output=sys.stderr)

    server.run(transport="stdio")