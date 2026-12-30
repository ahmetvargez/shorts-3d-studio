"""Lightweight async MCP stdio bridge calling shorts-assets-mcp and shorts-media-mcp."""

from __future__ import annotations

import json
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from common.paths import repo_root


def _unwrap_tool_result(result: Any) -> Any:
    """Extract JSON payload from MCP CallToolResult (supports mcp 2.x snake_case)."""
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        texts = [c.text for c in getattr(result, "content", []) if hasattr(c, "text")]
        raise RuntimeError(f"MCP tool error: {' '.join(texts)}")
    sc = getattr(result, "structured_content", None)
    if sc is None:
        sc = getattr(result, "structuredContent", None)
    if sc is not None:
        if isinstance(sc, dict) and "result" in sc and len(sc) == 1:
            return sc["result"]
        return sc
    texts = [c.text for c in getattr(result, "content", []) if hasattr(c, "text")]
    if not texts:
        return None
    if len(texts) == 1:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return texts[0]
    parsed = []
    for t in texts:
        try:
            parsed.append(json.loads(t))
        except json.JSONDecodeError:
            parsed.append(t)
    return parsed


@asynccontextmanager
async def connect_local_mcp(module_entry: str) -> AsyncIterator[ClientSession]:
    """Launch a local Python MCP server over stdio using the active interpreter."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", module_entry],
        cwd=str(repo_root()),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def call_mcp_tool(session: ClientSession, name: str, arguments: dict[str, Any]) -> Any:
    res = await session.call_tool(name, arguments=arguments)
    return _unwrap_tool_result(res)
