"""End-to-end check that a real MCP client can talk to the mounted SSE endpoint."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamablehttp_client

from leafgit.agent_sessions import AgentSessionStore
from leafgit.web.app import create_app


def _audited() -> list[tuple[str, str, bool]]:
    actions = AgentSessionStore().list_actions()
    return sorted((a.agent_source, a.tool_name, a.success) for a in actions)


@pytest.fixture
def live_server(config_dir: Path) -> Iterator[tuple[str, str | None]]:
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(config_dir=config_dir, auth_token="s3cret"),
            host="127.0.0.1",
            port=0,
            log_level="critical",
            timeout_graceful_shutdown=1,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}", "s3cret"
    server.should_exit = True
    thread.join(timeout=10)


async def test_sse_client_can_initialize_and_call_a_tool(
    live_server: tuple[str, str | None],
) -> None:
    base_url, token = live_server

    async def talk() -> tuple[list[str], bool]:
        async with (
            sse_client(
                f"{base_url}/mcp/sse?agent=claude",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
                sse_read_timeout=5,
            ) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("list_projects", {})
            return [tool.name for tool in tools.tools], bool(result.isError)

    names, is_error = await asyncio.wait_for(talk(), timeout=15)

    assert "compile_project" in names
    assert is_error is False
    assert _audited() == [("claude", "list_projects", True)]


async def test_streamable_http_client_can_call_a_tool(
    live_server: tuple[str, str | None],
) -> None:
    """agy only speaks Streamable HTTP."""
    base_url, token = live_server

    async def talk() -> tuple[bool, bool]:
        async with (
            streamablehttp_client(
                f"{base_url}/mcp/http?agent=agy",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
            ) as (read, write, _session_id),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("list_projects", {})
            failed = await session.call_tool("read_latex_file", {"rel_path": "x", "project": "no"})
            assert failed.isError
            return "list_projects" in [t.name for t in tools.tools], bool(result.isError)

    assert await asyncio.wait_for(talk(), timeout=20) == (True, False)
    assert _audited() == [("agy", "list_projects", True), ("agy", "read_latex_file", False)]
