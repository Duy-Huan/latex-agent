"""A stand-in for code-server: the same flags, an echo on its Unix socket, no download.

`FAKE_VSCODE` changes how it behaves: `crash`, `hang` (never listens), `stubborn` (ignores
SIGTERM) or `no-extension` (the extension install fails).
"""

from __future__ import annotations

import io
import json
import os
import signal
import sys
import tarfile
import time
from pathlib import Path


def archive(target: Path, version: str, arch: str, layout: bool = True) -> None:
    """Write a release tarball shaped like code-server's, holding this script."""
    source = Path(__file__).read_text(encoding="utf-8")
    body = f"#!{sys.executable}\n{source}".encode()
    name = f"code-server-{version}-linux-{arch}/bin/{'code-server' if layout else 'other'}"
    with tarfile.open(target, "w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))


def plant(app_dir: Path) -> None:
    """Put this script where `lgit vscode install` would have put code-server."""
    from leafgit import vscode_server

    binary = app_dir / "vscode" / "code-server" / "bin" / "code-server"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text(f"#!{sys.executable}\n" + Path(__file__).read_text("utf-8"), "utf-8")
    binary.chmod(0o755)
    versions = {
        "code_server": vscode_server.CODE_SERVER_VERSION,
        "latex_workshop": vscode_server.EXTENSION_VERSION,
    }
    (app_dir / "vscode" / "installed.json").write_text(json.dumps(versions), "utf-8")


def serve(path: str) -> None:
    import uvicorn
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import HTMLResponse, JSONResponse, Response
    from starlette.routing import Route, WebSocketRoute
    from starlette.websockets import WebSocket, WebSocketDisconnect

    async def echo(request: Request) -> Response:
        if request.url.path == "/" and request.method == "GET":
            folder = request.query_params.get("folder", "")
            return HTMLResponse(f"<!doctype html><title>fake</title><p id='folder'>{folder}</p>")
        return JSONResponse(
            {
                "method": request.method,
                "path": request.url.path,
                "query": request.url.query,
                "headers": dict(request.headers),
                "body": (await request.body()).decode(),
                "env": sorted(os.environ),
            }
        )

    async def socket(websocket: WebSocket) -> None:
        offered = websocket.scope.get("subprotocols") or [None]
        await websocket.accept(subprotocol=offered[0])
        await websocket.send_json(
            {"query": websocket.url.query, "headers": dict(websocket.headers)}
        )
        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                text = message.get("text")
                if text == "bye":
                    await websocket.close(code=4000)
                    return
                if text is None:
                    await websocket.send_bytes(message["bytes"])
                else:
                    await websocket.send_text(text)
        except WebSocketDisconnect:
            return

    methods = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    app = Starlette(
        routes=[
            WebSocketRoute("/{path:path}", socket),
            Route("/{path:path}", echo, methods=methods),
        ]
    )
    uvicorn.run(app, uds=path, log_level="warning")


def main(argv: list[str]) -> int:
    mode = os.environ.get("FAKE_VSCODE", "")
    if "--install-extension" in argv:
        if mode == "no-extension":
            print("bad extension", file=sys.stderr)
            return 1
        extensions = Path(argv[argv.index("--extensions-dir") + 1])
        extensions.mkdir(parents=True, exist_ok=True)
        (extensions / "extensions.json").write_text("[]", encoding="utf-8")
        return 0
    if mode == "crash":
        return 3
    if mode == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if mode in ("hang", "stubborn"):
        while True:
            time.sleep(1)
    serve(argv[argv.index("--socket") + 1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
