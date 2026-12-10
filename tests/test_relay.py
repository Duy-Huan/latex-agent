"""The relay between the browser and the tunnel; a local server stands in for the far end."""

from __future__ import annotations

import asyncio
import io
import os
import socket
import sys
import threading
import time
import zipfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import Response, StreamingResponse
from test_hosts import FakeRemote
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from leafgit import relay, server
from leafgit.web import app as web_app
from leafgit.web.app import create_app

TOKEN = "s3cret"


@pytest.fixture(autouse=True)
def fake_remote(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeRemote:
    fake = FakeRemote()
    monkeypatch.setitem(sys.modules, "leafgit.remote", fake)
    monkeypatch.setenv("LEAFGIT_APP_DIR", str(tmp_path / "app"))
    return fake


@pytest.fixture
def serve() -> Iterator[Any]:
    """Run ASGI apps on free local ports until the test ends."""
    running: list[tuple[uvicorn.Server, threading.Thread]] = []

    def start(app: Any) -> int:
        srv = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=0,
                log_level="critical",
                timeout_graceful_shutdown=1,
            )
        )
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not srv.started:
            assert time.monotonic() < deadline, "server did not start"
            time.sleep(0.02)
        running.append((srv, thread))
        return int(srv.servers[0].sockets[0].getsockname()[1])

    yield start
    for srv, thread in reversed(running):
        srv.should_exit = True
        thread.join(timeout=10)


@pytest.fixture
def token_file(tmp_path: Path) -> Path:
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n", encoding="utf-8")
    return path


def _far_end(closed: list[Any]) -> FastAPI:
    app = FastAPI()

    @app.api_route("/echo/{rest:path}", methods=["GET", "POST"])
    async def echo(request: Request) -> Response:
        body = (await request.body()).decode()
        response = Response(
            content=body,
            status_code=201,
            headers={
                "x-path": request.scope["raw_path"].decode(),
                "x-query": request.scope["query_string"].decode(),
                "x-host": request.headers["host"],
                "x-token": request.headers.get("x-leafgit-token", ""),
                "x-auth": request.headers.get("authorization", ""),
            },
        )
        response.set_cookie("a", "1")
        response.set_cookie("b", "2")
        return response

    @app.get("/events")
    async def events() -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            try:
                while True:
                    yield "data: tick\n\n"
                    await asyncio.sleep(0.05)
            finally:
                closed.append("events")

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.websocket("/ws/echo")
    async def ws_echo(websocket: WebSocket) -> None:
        await websocket.accept(subprotocol="chat" if websocket.scope["subprotocols"] else None)
        await websocket.send_text(
            f"{websocket.query_params['token']} {websocket.query_params.getlist('x')} "
            f"{websocket.headers['host']} {websocket.headers.get('origin')}"
        )
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                closed.append(message["code"])
                return
            if message.get("bytes") is not None:
                await websocket.send_bytes(message["bytes"][::-1])
            elif message["text"] == "bye":
                await websocket.close(code=4001)
                return
            elif message["text"] == "drop":
                raise RuntimeError("the far end failed")
            else:
                await websocket.send_text(message["text"].upper())

    return app


def _wait_for(condition: Any) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_forwards_requests_unchanged_with_the_token(
    serve: Any, token_file: Path, config_dir: Path
) -> None:
    far = serve(_far_end([]))
    port = serve(relay.create_relay("home-pc", far, token_file, config_dir))
    base = f"http://127.0.0.1:{port}"

    res = httpx.post(
        f"{base}/echo/a%20b%2Fc?q=%C3%A9&token=mine",
        content=b"hello",
        headers={"authorization": "Bearer agent", "x-leafgit-token": "forged", "origin": base},
    )
    assert (res.status_code, res.text) == (201, "hello")
    assert res.headers["x-path"] == "/echo/a%20b%2Fc"
    assert res.headers["x-query"] == "q=%C3%A9&token=mine"
    assert res.headers["x-host"] == f"127.0.0.1:{port}"
    assert res.headers["x-token"] == TOKEN
    assert res.headers["x-auth"] == "Bearer agent"
    assert res.headers.get_list("set-cookie")[1].startswith("b=2")

    chunked = httpx.post(f"{base}/echo/x", content=iter([b"one ", b"two"]))
    assert chunked.text == "one two"
    assert httpx.get(f"{base}/echo/x").text == ""


def test_streams_events_and_closes_the_far_end(
    serve: Any, token_file: Path, config_dir: Path
) -> None:
    closed: list[Any] = []
    port = serve(relay.create_relay("home-pc", serve(_far_end(closed)), token_file, config_dir))

    with httpx.stream("GET", f"http://127.0.0.1:{port}/events", timeout=5) as res:
        assert res.headers["content-type"].startswith("text/event-stream")
        assert next(res.iter_lines()) == "data: tick"  # arrives although the stream never ends
    _wait_for(lambda: closed == ["events"])


def test_forwards_websockets(serve: Any, token_file: Path, config_dir: Path) -> None:
    closed: list[Any] = []
    port = serve(relay.create_relay("home-pc", serve(_far_end(closed)), token_file, config_dir))
    url = f"ws://127.0.0.1:{port}/ws/echo?x=1&token=forged&x="
    origin = f"http://127.0.0.1:{port}"

    with connect(url, origin=origin, subprotocols=["chat"]) as ws:  # type: ignore[arg-type]
        assert ws.subprotocol == "chat"
        assert ws.recv() == f"{TOKEN} ['1', ''] 127.0.0.1:{port} {origin}"
        ws.send("hi")
        assert ws.recv() == "HI"
        ws.send(b"abc")
        assert ws.recv() == b"cba"
    _wait_for(lambda: closed == [1000])  # the browser leaving closes the far end

    for word, code in (("bye", 4001), ("drop", 1011)):
        with connect(url) as ws:
            ws.recv()
            ws.send(word)
            with pytest.raises(ConnectionClosed) as caught:
                ws.recv()
            assert caught.value.rcvd is not None and caught.value.rcvd.code == code


def test_refuses_other_sites_and_unknown_host_names(
    serve: Any, token_file: Path, config_dir: Path, fake_remote: FakeRemote
) -> None:
    port = serve(relay.create_relay("home-pc", serve(_far_end([])), token_file, config_dir))
    base = f"http://127.0.0.1:{port}"
    evil = {"origin": "http://evil.example"}

    assert httpx.post(f"{base}/echo/x", headers=evil).status_code == 403
    assert httpx.post(f"{base}/api/hosts/home-pc/disconnect", headers=evil).status_code == 403
    for path in ("/echo/x", "/api/hosts"):
        res = httpx.get(f"{base}{path}", headers={"host": "evil.example"})
        assert res.status_code == 403
    with (
        pytest.raises(InvalidStatus),
        connect(f"ws://127.0.0.1:{port}/ws/echo", origin=evil["origin"]),
    ):
        pass
    # A re-pointed public name: the browser believes it talks to evil.example.
    with (
        socket.create_connection(("127.0.0.1", port)) as sock,
        pytest.raises(InvalidStatus),
        connect("ws://evil.example/ws/echo", sock=sock),
    ):
        pass
    assert fake_remote.calls == []


def test_a_missing_tunnel_or_token_is_an_error(
    serve: Any, token_file: Path, config_dir: Path, fake_remote: FakeRemote
) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        dead = free.getsockname()[1]
    port = serve(relay.create_relay("<pc>", dead, token_file, config_dir))
    base = f"http://127.0.0.1:{port}"

    res = httpx.post(f"{base}/api/compile", json={})
    assert res.status_code == 502
    assert res.json()["detail"] == "Server '<pc>' is not reachable: the SSH tunnel is down."
    page = httpx.get(f"{base}/", headers={"accept": "text/html"})
    assert page.status_code == 502
    assert "&lt;pc&gt;" in page.text and "<pc>" not in page.text
    assert f"href='{server.url(server.DEFAULT_PORT)}'" in page.text
    assert "http-equiv='refresh'" not in page.text  # the user disconnected: it stays so
    fake_remote.lost.add("<pc>")
    page = httpx.get(f"{base}/", headers={"accept": "text/html"})
    assert "http-equiv='refresh'" in page.text and "Reconnecting" in page.text
    with pytest.raises(InvalidStatus), connect(f"ws://127.0.0.1:{port}/ws/events"):
        pass

    token_file.unlink()
    assert "token is gone" in httpx.get(f"{base}/api/projects").json()["detail"]
    with pytest.raises(InvalidStatus), connect(f"ws://127.0.0.1:{port}/ws/events"):
        pass


def test_answers_hosts_itself(
    serve: Any,
    token_file: Path,
    config_dir: Path,
    fake_remote: FakeRemote,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far = FastAPI()

    @far.api_route("/{path:path}", methods=["GET", "POST", "DELETE"])
    def anything() -> str:
        return "the server's"

    port = serve(relay.create_relay("home-pc", serve(far), token_file, config_dir))
    base = f"http://127.0.0.1:{port}"
    monkeypatch.setattr(server, "running", lambda: {"port": 9999})

    data = httpx.get(f"{base}/api/hosts").json()
    assert (data["here"], data["local"]["url"]) == ("home-pc", "http://127.0.0.1:9999")
    # Paths of that group are never passed on, even the ones the relay does not have.
    for path in ("/api/hosts/scan", "/api/hosts/home-pc/other"):
        assert httpx.get(f"{base}{path}").status_code == 404
    assert httpx.get(f"{base}/openapi-of-the-relay").json() == "the server's"

    # Leaving the server being shown: the answer comes first, then the relay is stopped.
    assert httpx.post(f"{base}/api/hosts/home-pc/disconnect").json() == {"name": "home-pc"}
    assert httpx.delete(f"{base}/api/hosts/home-pc").status_code == 200
    _wait_for(lambda: fake_remote.calls == [("disconnect", "home-pc"), ("remove", "home-pc")])


def test_works_with_the_real_server_and_its_token(
    serve: Any, token_file: Path, config_dir: Path
) -> None:
    far = serve(create_app(config_dir=config_dir, auth_token=TOKEN))
    port = serve(relay.create_relay("home-pc", far, token_file, config_dir))
    base = f"http://127.0.0.1:{port}"

    assert httpx.get(f"http://127.0.0.1:{far}/api/projects").status_code == 401
    assert httpx.get(f"{base}/api/projects").json()["projects"] == []
    assert "LeafGit" in httpx.get(f"{base}/").text
    res = httpx.post(f"{base}/api/projects/missing/activate", headers={"origin": base})
    assert res.status_code == 404
    with connect(f"ws://127.0.0.1:{port}/ws/events", origin=base) as ws:  # type: ignore[arg-type]
        ws.ping().wait(timeout=5)


@pytest.mark.parametrize(
    "host",
    ["", "localhost", "pc", "127.0.0.1:8801", "[::1]:1", "a.local", "b.ts.net", "x.internal"]
    + ["evil.example", "allowed.example", "[bad", "10.0.0.1"],
)
def test_same_protections_as_the_web_app(host: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEAFGIT_ALLOWED_HOSTS", "allowed.example")
    for origin in (None, f"http://{host}", "http://evil.example", "http://[bad"):
        headers = {"host": host} | ({} if origin is None else {"origin": origin})
        assert relay._same_origin(headers) == web_app._same_origin(headers)
        assert relay._trusted_host(headers) == web_app._trusted_host(headers)
    assert relay._SAFE_METHODS == web_app._SAFE_METHODS


def test_main_listens_on_localhost_only(
    monkeypatch: pytest.MonkeyPatch, token_file: Path, config_dir: Path
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: seen.update(options, app=app))
    relay.main(
        ["--name", "home-pc", "--listen", "8801", "--upstream", "40000"]
        + ["--token-file", str(token_file), "--config-dir", str(config_dir)]
    )
    assert (seen["host"], seen["port"]) == ("127.0.0.1", 8801)
    assert seen["access_log"] is False


def test_reconnects_with_backoff(
    config_dir: Path, fake_remote: FakeRemote, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    error = fake_remote.RemoteError("No route to host")
    answers: list[Any] = [error, error, error, OSError("full"), True, False]
    waits: list[float] = []

    def reconnect(folder: Path, name: str) -> bool:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return bool(answer)

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if not answers:
            raise asyncio.CancelledError

    monkeypatch.setattr(fake_remote, "reconnect", reconnect)
    monkeypatch.setattr(relay, "MAX_DELAY", 10.0)
    monkeypatch.setattr(relay.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(relay._keep_connected(config_dir, "home-pc"))
    assert waits == [2, 4, 8, 10, 10, 2, 2]
    log = capsys.readouterr().err
    assert "next try in 4 s: No route to host" in log and "Reconnected to home-pc." in log


def test_the_running_relay_keeps_watching(
    serve: Any,
    token_file: Path,
    config_dir: Path,
    fake_remote: FakeRemote,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    looked: list[str] = []
    monkeypatch.setattr(relay, "CHECK_EVERY", 0.01)
    monkeypatch.setattr(fake_remote, "reconnect", lambda folder, name: looked.append(name))
    serve(relay.create_relay("home-pc", 1, token_file, config_dir))
    _wait_for(lambda: len(looked) > 2)


def test_uploads_a_template_zip_through_the_tunnel(
    serve: Any, token_file: Path, config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Researcher")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "researcher@example.com")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zf:  # stored, so the upload is really this large
        zf.writestr("main.tex", "\\documentclass{article}\n")
        zf.writestr("figure.bin", os.urandom(8 * 1024 * 1024))
    far = serve(create_app(config_dir=config_dir, auth_token=TOKEN))
    port = serve(relay.create_relay("home-pc", far, token_file, config_dir))
    base = f"http://127.0.0.1:{port}"
    made = httpx.post(
        f"{base}/api/projects/new-zip",
        data={"name": "p", "parent": str(tmp_path)},
        files={"file": ("t.zip", data.getvalue(), "application/zip")},
        headers={"origin": base},
        timeout=60,
    )
    assert made.status_code == 201, made.text
    assert (tmp_path / "p" / "figure.bin").stat().st_size == 8 * 1024 * 1024
