"""The VS Code tab: start code-server and reverse-proxy it under `/vscode/`.

web/app.py puts `/vscode` behind the token, Host and Origin checks of `/api`; the WebSocket
check is passed in. LeafGit's token and cookie are removed from everything forwarded.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qsl, urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request, WebSocket
from fastapi.responses import JSONResponse, RedirectResponse, Response
from websockets.asyncio.client import unix_connect
from websockets.exceptions import WebSocketException

from leafgit import vscode_server
from leafgit.compiler import prepare_build_dir
from leafgit.relay import _HOP_BY_HOP, _METHODS, _Relayed

PREFIX = "/vscode"
_SECRET_HEADERS = {"authorization", "x-leafgit-token", "cookie"}
_COOKIE_PREFIX = "leafgit_token"


def _cookies(header: str) -> str:
    """The browser's cookies without LeafGit's (those of every port: they hold tokens)."""
    kept = [c.strip() for c in header.split(";")]
    return "; ".join(c for c in kept if c and not c.startswith(_COOKIE_PREFIX))


def _headers(raw: list[tuple[bytes, bytes]]) -> list[tuple[bytes, bytes]]:
    drop = _HOP_BY_HOP | _SECRET_HEADERS
    headers = [(k, v) for k, v in raw if k.decode("latin-1").lower() not in drop]
    cookie = "; ".join(v.decode("latin-1") for k, v in raw if k.lower() == b"cookie")
    if kept := _cookies(cookie):
        headers.append((b"cookie", kept.encode("latin-1")))
    return headers


def _target(scope: Any) -> str:
    """The path and query for code-server: no prefix, no token."""
    path = "/" + scope["raw_path"].decode("latin-1").split("/", 2)[2]
    query = parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)
    text = urlencode([(k, v) for k, v in query if k != "token"])
    return f"{path}?{text}" if text else path


def vscode_router(
    active_project: Callable[[], Any],
    allowed: Callable[[WebSocket, str | None], bool],
) -> tuple[APIRouter, Callable[[], None]]:
    """The routes, and what the server calls on shutdown."""
    router = APIRouter()
    started: list[int] = []  # the code-server this web server started, to stop with it
    clients: dict[str, httpx.AsyncClient] = {}

    def _client() -> httpx.AsyncClient:
        path = str(vscode_server.socket_path())
        if path not in clients:
            clients[path] = httpx.AsyncClient(
                transport=httpx.AsyncHTTPTransport(uds=path),
                timeout=httpx.Timeout(None, connect=5),
                trust_env=False,
            )
        return clients[path]

    @router.get("/api/vscode/server")
    def vscode_status() -> dict[str, Any]:
        return vscode_server.status()

    @router.post("/api/vscode/start")
    def vscode_start() -> dict[str, str]:
        project = active_project()
        folder = project.path.resolve()
        if not folder.is_dir():
            raise HTTPException(status_code=404, detail=f"No such folder: {folder}")
        before = vscode_server.running()
        try:
            pid = vscode_server.start()
        except (vscode_server.VSCodeError, OSError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if pid != before:
            started[:] = [pid]
        # LaTeX Workshop writes to build/ too: it must ignore itself in Git before that.
        prepare_build_dir(folder)
        return {"project": project.name, "folder": str(folder)}

    def _stop_own() -> None:
        if started and vscode_server.running() == started[0]:
            vscode_server.stop()

    @router.api_route(PREFIX, methods=["GET", "HEAD"], include_in_schema=False)
    def vscode_root(request: Request) -> RedirectResponse:
        query = request.url.query
        return RedirectResponse(f"{PREFIX}/" + (f"?{query}" if query else ""))

    @router.api_route(PREFIX + "/{path:path}", methods=_METHODS, include_in_schema=False)
    async def forward(request: Request) -> Response:
        has_body = {"content-length", "transfer-encoding"} & set(request.headers)
        client = _client()
        outgoing = client.build_request(
            request.method,
            "http://code-server" + _target(request.scope),
            content=request.stream() if has_body else None,
        )
        headers = _headers(request.headers.raw)  # the browser's own, Host included
        outgoing.headers = httpx.Headers(headers)
        if has_body and "content-length" not in request.headers:
            outgoing.headers["transfer-encoding"] = "chunked"
        try:
            answer = await client.send(outgoing, stream=True)
        except httpx.HTTPError:
            detail = "VS Code is not running. Open the VS Code tab again."
            return JSONResponse({"detail": detail}, status_code=503)
        return _Relayed(answer)

    @router.websocket(PREFIX + "/{path:path}")
    async def forward_socket(websocket: WebSocket) -> None:
        if not allowed(websocket, websocket.query_params.get("token")):
            await websocket.close(code=1008)
            return
        headers = websocket.headers
        try:
            upstream = await unix_connect(
                str(vscode_server.socket_path()),
                f"ws://{headers.get('host', 'localhost')}{_target(websocket.scope)}",
                origin=headers.get("origin"),  # type: ignore[arg-type]
                subprotocols=websocket.scope.get("subprotocols") or None,
                additional_headers={"cookie": _cookies(headers.get("cookie", ""))},
                compression=None,
                max_size=None,
            )
        except (OSError, ValueError, WebSocketException):
            await websocket.close(code=1011)
            return
        await websocket.accept(subprotocol=upstream.subprotocol)

        async def _to_server() -> None:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                text = message.get("text")
                await upstream.send(message["bytes"] if text is None else text)

        async def _to_browser() -> None:
            async for data in upstream:
                if isinstance(data, str):
                    await websocket.send_text(data)
                else:
                    await websocket.send_bytes(data)

        pumps = [asyncio.create_task(_to_server()), asyncio.create_task(_to_browser())]
        try:
            await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for pump in pumps:
                pump.cancel()
            await asyncio.gather(*pumps, return_exceptions=True)
            await upstream.close()
        # 1005/1006 only describe a lost connection and cannot be sent.
        code = upstream.close_code
        with contextlib.suppress(Exception):  # the browser may be gone already
            await websocket.close(code=1011 if code in (None, 1005, 1006) else code)

    return router, _stop_own
