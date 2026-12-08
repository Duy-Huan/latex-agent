"""End-to-end check that a real MCP client can talk to the mounted SSE endpoint."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client, streamablehttp_client

from leafgit import mcp_server
from leafgit.agent_sessions import AgentSessionStore
from leafgit.registry import ProjectRegistry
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


async def test_streamable_http_bare_mcp_no_redirect_and_auth_401(
    live_server: tuple[str, str | None],
) -> None:
    """Streamable HTTP works directly at /mcp (no redirect), enforces auth, and tracks ?agent=."""
    base_url, token = live_server

    async with httpx.AsyncClient(follow_redirects=False, timeout=5) as unauth:
        post_res = await unauth.post(f"{base_url}/mcp", json={})
        get_res = await unauth.get(f"{base_url}/mcp")
    assert post_res.status_code == 401
    assert get_res.status_code == 401

    async def talk() -> tuple[bool, bool]:
        async with (
            httpx.AsyncClient(
                headers={"Authorization": f"Bearer {token}"},
                follow_redirects=False,
                timeout=5,
            ) as http_client,
            streamable_http_client(
                f"{base_url}/mcp?agent=codex",
                http_client=http_client,
            ) as (read, write, _session_id),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("list_projects", {})
            return "list_projects" in [t.name for t in tools.tools], bool(result.isError)

    assert await asyncio.wait_for(talk(), timeout=15) == (True, False)
    assert _audited() == [("codex", "list_projects", True)]


async def test_mcp_project_lock_serializes_same_project_without_blocking_others(
    live_server: tuple[str, str | None],
    config_dir: Path,
    sample_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Calls on one project run one at a time without blocking list_projects or GET /."""
    base_url, token = live_server
    ProjectRegistry(config_dir=config_dir).add_project(
        name="paper1",
        local_path=sample_git_repo,
        overleaf_id="ol_123",
    )

    first_entered = threading.Event()
    release_first = threading.Event()
    second_queuing = threading.Event()
    second_entered = threading.Event()
    order: list[str] = []

    orig_lock_key = mcp_server._lock_key

    def traced_lock_key(fn: Any, arguments: dict[str, Any]) -> str:
        key = orig_lock_key(fn, arguments)
        if arguments.get("tag") == "second":
            second_queuing.set()
        return key

    monkeypatch.setattr(mcp_server, "_lock_key", traced_lock_key)

    @mcp_server.mcp.tool()
    def _test_slow_project_tool(project: str | None = None, tag: str = "") -> dict[str, str]:
        order.append(f"{tag}:enter")
        if tag == "first":
            first_entered.set()
            assert release_first.wait(timeout=10)
        else:
            second_entered.set()
        order.append(f"{tag}:exit")
        return {"project": project or "", "tag": tag}

    async def call_slow(agent: str, tag: str) -> bool:
        async with (
            httpx.AsyncClient(
                headers={"Authorization": f"Bearer {token}"},
                follow_redirects=False,
                timeout=15,
            ) as http_client,
            streamable_http_client(
                f"{base_url}/mcp?agent={agent}",
                http_client=http_client,
            ) as (read, write, _session_id),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            res = await session.call_tool(
                "_test_slow_project_tool",
                {"project": "paper1", "tag": tag},
            )
            return bool(res.isError)

    async def call_list_projects() -> bool:
        async with (
            httpx.AsyncClient(
                headers={"Authorization": f"Bearer {token}"},
                follow_redirects=False,
                timeout=5,
            ) as http_client,
            streamable_http_client(
                f"{base_url}/mcp?agent=agy",
                http_client=http_client,
            ) as (read, write, _session_id),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            res = await session.call_tool("list_projects", {})
            return bool(res.isError)

    try:
        task1 = asyncio.create_task(call_slow("claude", "first"))
        assert await asyncio.to_thread(first_entered.wait, 10)

        task2 = asyncio.create_task(call_slow("codex", "second"))
        assert await asyncio.to_thread(second_queuing.wait, 10)

        # While task1 holds paper1's lock and task2 waits on it, list_projects and GET / run freely.
        assert await asyncio.wait_for(call_list_projects(), timeout=10) is False
        async with httpx.AsyncClient(timeout=5) as web_client:
            index_res = await web_client.get(f"{base_url}/")
        assert index_res.status_code == 200
        assert "LeafGit" in index_res.text

        # task2 is still blocked behind task1 on paper1's lock.
        assert second_entered.is_set() is False

        release_first.set()
        err1, err2 = await asyncio.wait_for(asyncio.gather(task1, task2), timeout=15)
        assert err1 is False
        assert err2 is False
        assert second_entered.is_set() is True
        assert order == ["first:enter", "first:exit", "second:enter", "second:exit"]
    finally:
        release_first.set()
        mcp_server.mcp.remove_tool("_test_slow_project_tool")
