"""The laptop's port for one server: `python -P -m leafgit.relay`, started by `remote.connect`.

It answers `/api/hosts...` itself and forwards everything else to the SSH tunnel, adding the
server's token. It never does the server's work here: without a tunnel the answer is an error.
A tunnel that drops (sleep, another network) is opened again; one the user closed is not.

Because it adds the credential, it refuses what web/app.py refuses: unknown host names and
requests that a browser makes for another site.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import html
import importlib
import ipaddress
import os
import sys
from collections.abc import AsyncIterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx
import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.types import Receive, Scope, Send
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from leafgit import server
from leafgit.web.hosts import hosts_router

# These two must stay equal to web/app.py's (tests/test_relay.py compares them); importing
# that module would build a whole Web IDE in this process.
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".ts.net")

# Headers that describe one connection, not the message.
_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}
_TOKEN_HEADER = "x-leafgit-token"
_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
CHECK_EVERY = 2.0  # seconds between looks at the tunnel
MAX_DELAY = 60.0  # the longest wait between two tries to reconnect


def _same_origin(headers: Mapping[str, str]) -> bool:
    """True unless a browser says the request comes from another site (CLI/MCP send no Origin)."""
    origin = headers.get("origin")
    try:
        return origin is None or urlsplit(origin).netloc == headers.get("host")
    except ValueError:
        return False


def _trusted_host(headers: Mapping[str, str]) -> bool:
    """Reject public DNS names, which a hostile page can re-point at this port (rebinding)."""
    try:
        host = urlsplit(f"//{headers.get('host', '')}").hostname
    except ValueError:
        return False
    if not host or "." not in host or host.endswith(_LOCAL_SUFFIXES):
        return True
    allowed = os.environ.get("LEAFGIT_ALLOWED_HOSTS", "")
    if host in {h.strip().lower() for h in allowed.split(",")}:
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _local_url() -> str:
    state = server.running()
    return server.url(state["port"] if state else server.DEFAULT_PORT)


async def _keep_connected(config_dir: Path, name: str) -> None:
    """Reopen a dropped tunnel, waiting twice as long after each failure."""
    remote: Any = importlib.import_module("leafgit.remote")
    delay = CHECK_EVERY
    while True:
        await asyncio.sleep(delay)
        try:
            if await asyncio.to_thread(remote.reconnect, config_dir, name):
                print(f"Reconnected to {name}.", file=sys.stderr, flush=True)
            delay = CHECK_EVERY
        except (remote.RemoteError, OSError) as exc:
            delay = min(delay * 2, MAX_DELAY)
            print(
                f"Reconnect failed, next try in {delay:.0f} s: {exc}", file=sys.stderr, flush=True
            )


class _Relayed(StreamingResponse):
    """The server's answer, passed on as it arrives."""

    def __init__(self, upstream: httpx.Response) -> None:
        super().__init__(upstream.aiter_raw(), status_code=upstream.status_code)
        self.upstream = upstream
        self.raw_headers = [
            (key.lower(), value)
            for key, value in upstream.headers.raw
            if key.decode("latin-1").lower() not in _HOP_BY_HOP
        ]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:  # also when the browser left in the middle of an event stream
            await self.upstream.aclose()


def create_relay(name: str, upstream: int, token_file: Path, config_dir: Path) -> FastAPI:
    """The relay for server `name`, whose tunnel starts at 127.0.0.1:`upstream`."""
    # Long compiles and event streams are normal; only a missing tunnel should fail fast.
    client = httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5), trust_env=False)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(_keep_connected(config_dir, name))
        yield
        task.cancel()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    def _token() -> str:
        return token_file.read_text(encoding="utf-8").strip()

    def _unreachable(request: Request, reason: str) -> Response:
        detail = f"Server '{name}' is not reachable: {reason}"
        if "text/html" not in request.headers.get("accept", ""):
            return JSONResponse({"detail": detail}, status_code=502)
        # While the relay is reconnecting, the page comes back by itself.
        remote: Any = importlib.import_module("leafgit.remote")
        refresh = (
            "<meta http-equiv='refresh' content='5'><p>Reconnecting…</p>"
            if remote.dropped(config_dir, name)
            else ""
        )
        page = (
            f"<!doctype html><meta charset='utf-8'><title>LeafGit</title>{refresh}"
            f"<p>{html.escape(detail)}"
            f"</p><p>Nothing was run on this machine. <a href='{_local_url()}'>Back to this "
            f"machine</a>, or connect again: <code>lgit connect {html.escape(name)}</code></p>"
        )
        return HTMLResponse(page, status_code=502)

    @app.middleware("http")
    async def guard(request: Request, call_next: Any) -> Any:
        if not _trusted_host(request.headers):
            return JSONResponse({"detail": "Unknown host name."}, status_code=403)
        if request.method not in _SAFE_METHODS and not _same_origin(request.headers):
            return JSONResponse({"detail": "Cross-origin request."}, status_code=403)
        return await call_next(request)

    app.include_router(hosts_router(config_dir, here=name, local_url=lambda _: _local_url()))

    @app.api_route("/{path:path}", methods=_METHODS)
    async def forward(request: Request) -> Response:
        path = request.url.path
        if path == "/api/hosts" or path.startswith("/api/hosts/"):
            # Never the server's own list: these are always about this machine.
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        try:
            token = _token()
        except OSError:
            return _unreachable(request, "its token is gone; connect again.")
        headers = [
            (key, value)
            for key, value in request.headers.raw
            if key.decode("latin-1") not in _HOP_BY_HOP | {_TOKEN_HEADER}
        ]
        headers.append((_TOKEN_HEADER.encode(), token.encode()))
        query = request.scope["query_string"]
        url = httpx.URL(
            scheme="http",
            host="127.0.0.1",
            port=upstream,
            raw_path=request.scope["raw_path"] + (b"?" + query if query else b""),
        )
        has_body = {"content-length", "transfer-encoding"} & set(request.headers)
        outgoing = client.build_request(
            request.method, url, content=request.stream() if has_body else None
        )
        outgoing.headers = httpx.Headers(headers)  # the browser's own, Host included
        if has_body and "content-length" not in request.headers:
            outgoing.headers["transfer-encoding"] = "chunked"
        try:
            answer = await client.send(outgoing, stream=True)
        except httpx.HTTPError:
            return _unreachable(request, "the SSH tunnel is down.")
        return _Relayed(answer)

    @app.websocket("/{path:path}")
    async def forward_socket(websocket: WebSocket) -> None:
        headers = websocket.headers
        if not _same_origin(headers) or not _trusted_host(headers):
            await websocket.close(code=1008)
            return
        query = parse_qsl(websocket.scope["query_string"].decode("latin-1"), keep_blank_values=True)
        try:
            query = [(k, v) for k, v in query if k != "token"] + [("token", _token())]
            # The URI carries the browser's Host, so the server's Origin check still holds.
            uri = f"ws://{headers['host']}{websocket.scope['raw_path'].decode('latin-1')}"
            tunnel = await connect(
                f"{uri}?{urlencode(query)}",
                host="127.0.0.1",
                port=upstream,
                origin=headers.get("origin"),  # type: ignore[arg-type]
                subprotocols=websocket.scope.get("subprotocols") or None,
                proxy=None,
                max_size=None,
            )
        except (OSError, KeyError, ValueError, WebSocketException):
            await websocket.close(code=1011)
            return
        await websocket.accept(subprotocol=tunnel.subprotocol)

        async def _to_server() -> None:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                text = message.get("text")
                await tunnel.send(message["bytes"] if text is None else text)

        async def _to_browser() -> None:
            async for data in tunnel:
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
            await tunnel.close()
        # 1005/1006 only describe a lost connection and cannot be sent.
        code = tunnel.close_code
        with contextlib.suppress(Exception):  # the browser may be gone already
            await websocket.close(code=1011 if code in (None, 1005, 1006) else code)

    return app


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="leafgit.relay", description=__doc__)
    parser.add_argument("--name", required=True, help="Server name.")
    parser.add_argument("--listen", required=True, type=int, help="Port on 127.0.0.1.")
    parser.add_argument("--upstream", required=True, type=int, help="Local end of the tunnel.")
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--config-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    uvicorn.run(
        create_relay(args.name, args.upstream, args.token_file, args.config_dir),
        host="127.0.0.1",  # never anything else: whoever reaches this port has the server
        port=args.listen,
        server_header=False,
        date_header=False,
        access_log=False,
        timeout_graceful_shutdown=2,  # open terminals and event streams never end by themselves
    )


if __name__ == "__main__":
    main()
