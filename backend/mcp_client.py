"""Thin async wrapper around an MCP ClientSession connected to
mcp_server/server.py over stdio, plus conversion of MCP tool schemas into
the OpenAI/Together function-calling `tools=[...]` format."""
from __future__ import annotations

import asyncio
import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

_REPO_ROOT = Path(__file__).resolve().parent.parent


class SapMcpClient:
    def __init__(self) -> None:
        self._stack = AsyncExitStack()
        self._session: ClientSession | None = None
        self._lock = asyncio.Lock()
        self._tools_cache: list[dict] | None = None

    async def connect(self) -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            cwd=str(_REPO_ROOT),
        )
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()

    async def close(self) -> None:
        await self._stack.aclose()

    async def list_tools_openai_schema(self) -> list[dict]:
        if self._tools_cache is not None:
            return self._tools_cache
        assert self._session is not None, "MCP client not connected"
        result = await self._session.list_tools()
        schema = []
        for tool in result.tools:
            schema.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema,
                },
            })
        self._tools_cache = schema
        return schema

    async def call_tool(self, name: str, arguments: dict) -> dict | str:
        assert self._session is not None, "MCP client not connected"
        async with self._lock:
            result = await self._session.call_tool(name, arguments)
        texts = [block.text for block in result.content if hasattr(block, "text")]
        combined = "\n".join(texts)
        try:
            return json.loads(combined)
        except (json.JSONDecodeError, ValueError):
            return combined
