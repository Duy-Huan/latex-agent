"""The Web IDE for the matrix: the real app, recording which routes and MCP tools were used."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import uvicorn

from leafgit import mcp_server
from leafgit.web.app import create_app


def route_names(routes: list[Any]) -> list[str]:
    """Every HTTP and WebSocket route of the app as "METHOD /path"."""
    found: list[str] = []
    for route in routes:
        if inner := getattr(route, "original_router", None):
            found += route_names(inner.routes)
            continue
        path = getattr(route, "path", None)
        if path is None or path in ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"):
            continue
        if path == "/mcp":  # Streamable HTTP, and the mount that serves SSE
            found += ["MCP /mcp", "MCP /mcp/sse"]
            continue
        methods = getattr(route, "methods", None)
        if methods:
            found += [f"{m} {path}" for m in sorted(methods - {"HEAD"})]
        else:
            found.append(f"WS {path}")
    return sorted(set(found))


def recording(app: Any, hits: Path) -> Any:
    async def wrapped(scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await app(scope, receive, send)
            return

        def name(status: int) -> str:
            route = scope.get("route")
            method = scope.get("method", "WS") if scope["type"] == "http" else "WS"
            label = f"{method} {getattr(route, 'path', scope['path'])}"
            if scope["path"].startswith("/mcp"):
                label = "MCP /mcp/sse" if scope["path"].startswith("/mcp/sse") else "MCP /mcp"
            with hits.open("a", encoding="utf-8") as fp:
                fp.write(json.dumps({"route": label, "status": status}) + "\n")
            return label

        async def tell(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                label = name(message["status"]).encode()
                message["headers"] = [*message.get("headers", []), (b"x-qa-route", label)]
            elif message["type"] == "websocket.accept":
                name(101)
            await send(message)

        await app(scope, receive, tell)

    return wrapped


def main() -> None:
    port, hits = int(sys.argv[1]), Path(sys.argv[2])
    app = create_app(config_dir=Path(os.environ["LEAFGIT_CONFIG_DIR"]))
    mcp_hits = hits.with_suffix(".mcp")
    for tool, function in list(mcp_server.MCP_TOOL_FUNCTIONS.items()):

        def spy(*args: Any, __tool: str = tool, __fn: Any = function, **kwargs: Any) -> Any:
            with mcp_hits.open("a", encoding="utf-8") as fp:
                fp.write(__tool + "\n")
            return __fn(*args, **kwargs)

        spy.__signature__ = __import__("inspect").signature(function)  # type: ignore[attr-defined]
        spy.__doc__, spy.__name__ = function.__doc__, function.__name__
        spy.__annotations__ = function.__annotations__
        mcp_server.MCP_TOOL_FUNCTIONS[tool] = spy
    inventory = hits.with_suffix(".inventory")
    inventory.write_text(json.dumps(route_names(app.routes)), encoding="utf-8")
    uvicorn.run(recording(app, hits), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
