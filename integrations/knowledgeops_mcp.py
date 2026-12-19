import os
from typing import Any
from uuid import UUID

import httpx
from mcp.server import MCPServer

server = MCPServer("KnowledgeOps")

api_url = os.getenv(
    "KNOWLEDGEOPS_API_URL", "http://127.0.0.1:8000"
).rstrip("/")

@server.tool()
async def search_documents(
    workspace_id: UUID, query: str, limit: int = 3
) -> dict[str, list[dict[str, Any]]]:
    """Search a KnowledgeOps workspace for ranked document passages."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{api_url}/workspaces/{workspace_id}/search",
            json={"query": query, "limit": limit},
        )
        response.raise_for_status()

    return {"results": response.json()}


@server.tool()
async def ask_question(
    workspace_id: UUID, query: str, limit: int = 3
) -> dict[str, Any]:
    """Ask a question about a KnowledgeOps workspace and return an answer with citations."""
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(600.0, connect=5.0)
    ) as client:
        response = await client.post(
            f"{api_url}/workspaces/{workspace_id}/answer",
            json={"query": query, "limit": limit},
        )
        response.raise_for_status()
        return response.json()

if __name__ == "__main__":
    server.run(transport="stdio")