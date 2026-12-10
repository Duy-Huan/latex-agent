"""`lgit vscode`, the code-server process and the `/vscode/` proxy, with a fake code-server."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import uvicorn
from typer.testing import CliRunner
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from leafgit import cli_vscode, server, vscode_server
from leafgit.cli import app as cli
from leafgit.registry import ProjectRegistry
from leafgit.web.app import create_app
from tests.qa import fake_code_server

TOKEN = "secret-token"


@pytest.fixture
def app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("LEAFGIT_APP_DIR", str(tmp_path / "app"))
    monkeypatch.delenv("FAKE_VSCODE", raising=False)
    yield tmp_path / "app"
    vscode_server.stop()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Point the pinned downloads at local files."""

    def make(layout: bool = True) -> None:
        archive, vsix = tmp_path / "cs.tar.gz", tmp_path / "lw.vsix"
        fake_code_server.archive(
            archive, vscode_server.CODE_SERVER_VERSION, vscode_server.arch(), layout
        )
        vsix.write_bytes(b"vsix")
        monkeypatch.setattr(vscode_server, "CODE_SERVER_URL", archive.as_uri())
        monkeypatch.setattr(
            vscode_server, "CODE_SERVER_SHA256", {vscode_server.arch(): _sha(archive)}
        )
        monkeypatch.setattr(vscode_server, "EXTENSION_URL", vsix.as_uri())
        monkeypatch.setattr(vscode_server, "EXTENSION_SHA256", _sha(vsix))

    make()
    return make


@pytest.fixture
def installed(app_dir: Path, release: Callable[..., None]) -> Path:
    vscode_server.install()
    return app_dir


def test_install_status_and_remove(app_dir: Path, release: Callable[..., None]) -> None:
    assert vscode_server.status()["installed"] is False
    vscode_server.install()
    state = vscode_server.status()
    assert state["installed"] and not state["outdated"] and not state["running"]
    settings = app_dir / "vscode/data/User/settings.json"
    assert json.loads(settings.read_text())["latex-workshop.latex.outDir"].endswith("/build")
    assert (app_dir / "vscode/extensions/extensions.json").is_file()
    assert not list((app_dir / "vscode").glob("stage-*"))

    settings.write_text('{"mine": 1}')
    vscode_server.install()  # a reinstall keeps the author's settings
    assert settings.read_text() == '{"mine": 1}'

    assert vscode_server.remove() is True
    assert vscode_server.remove() is False


def test_installed_versions_needs_the_binary(installed: Path) -> None:
    vscode_server.binary().unlink()
    assert vscode_server.installed_versions() is None


def test_install_refuses(app_dir: Path, release: Callable[..., None], monkeypatch: Any) -> None:
    monkeypatch.setenv("FAKE_VSCODE", "no-extension")
    with pytest.raises(vscode_server.VSCodeError, match="bad extension"):
        vscode_server.install()
    assert vscode_server.installed_versions() is None

    release(layout=False)
    with pytest.raises(vscode_server.VSCodeError, match="layout"):
        vscode_server.install()

    monkeypatch.setattr(vscode_server, "EXTENSION_SHA256", "0" * 64)
    with pytest.raises(vscode_server.VSCodeError, match="Checksum"):
        vscode_server.install()

    monkeypatch.setattr(vscode_server, "CODE_SERVER_URL", (app_dir / "missing").as_uri())
    with pytest.raises(vscode_server.VSCodeError, match="Could not download"):
        vscode_server.install()

    monkeypatch.setattr(vscode_server.platform, "machine", lambda: "riscv64")
    with pytest.raises(vscode_server.VSCodeError, match="riscv64"):
        vscode_server.install()


def test_socket_path_and_private_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEAFGIT_APP_DIR", "/a")
    assert vscode_server.socket_path() == Path("/a/vscode/run/code.sock")
    monkeypatch.setenv("LEAFGIT_APP_DIR", "/" + "x" * 120)
    long = vscode_server.socket_path()
    assert long.parent.name.startswith("leafgit-vscode-") and len(str(long)) < 108

    link = tmp_path / "link"
    link.symlink_to(tmp_path)
    with pytest.raises(vscode_server.VSCodeError, match="private folder"):
        vscode_server._private_dir(link)


def test_environment_keeps_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LEAFGIT_AUTH_TOKEN", "PASSWORD", "VSCODE_IPC_HOOK_CLI", "PYTHONPATH", "KEPT"):
        monkeypatch.setenv(name, "x")
    env = vscode_server.clean_env()
    assert "KEPT" in env and "PYTHONPATH" in env
    assert not {"LEAFGIT_AUTH_TOKEN", "PASSWORD", "VSCODE_IPC_HOOK_CLI"} & set(env)
    monkeypatch.setattr(server, "is_installed", lambda: True)
    assert "PYTHONPATH" not in vscode_server.clean_env()


def test_start_reuse_and_stop(installed: Path) -> None:
    pid = vscode_server.start()
    assert vscode_server.start() == pid
    path = vscode_server.socket_path()
    assert path.is_socket() and path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert vscode_server.status()["running"]
    assert vscode_server.stop() is True
    assert not path.exists()
    assert vscode_server.stop() is False


def test_a_recycled_process_number_is_not_ours(installed: Path) -> None:
    vscode_server._process_file().write_text(json.dumps({"pid": os.getpid()}))
    assert vscode_server.running() is None


def test_start_failures(
    app_dir: Path, release: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(vscode_server.VSCodeError, match="lgit vscode install"):
        vscode_server.start()
    vscode_server.install()
    monkeypatch.setenv("FAKE_VSCODE", "crash")
    with pytest.raises(vscode_server.VSCodeError, match="did not start"):
        vscode_server.start()
    monkeypatch.setenv("FAKE_VSCODE", "hang")
    monkeypatch.setattr(vscode_server, "START_TIMEOUT", 0.5)
    with pytest.raises(vscode_server.VSCodeError, match="did not start"):
        vscode_server.start()
    assert vscode_server.running() is None


def test_stop_kills_what_ignores_sigterm(installed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vscode_server, "STOP_TIMEOUT", 0.3)
    path = vscode_server.socket_path()
    proc = subprocess.Popen(
        [str(vscode_server.binary()), "--socket", str(path)],
        env={**os.environ, "FAKE_VSCODE": "stubborn"},
        start_new_session=True,
    )
    vscode_server._process_file().write_text(json.dumps({"pid": proc.pid}))
    time.sleep(0.5)  # until it ignores the signal
    assert vscode_server.stop() is True
    assert proc.wait(timeout=5) == -9


def test_lgit_down_stops_it(installed: Path, config_dir: Path) -> None:
    vscode_server.start()
    assert server.down() is False  # no LeafGit server, but code-server goes too
    assert vscode_server.running() is None


@pytest.fixture
def web(config_dir: Path, sample_git_repo: Path, app_dir: Path) -> Iterator[SimpleNamespace]:
    """A real server with a token; the project is the sample repo."""
    ProjectRegistry(config_dir).add_project("paper", str(sample_git_repo), "local_only")
    uv = uvicorn.Server(
        uvicorn.Config(
            create_app(config_dir=config_dir, auth_token=TOKEN),
            host="127.0.0.1",
            port=0,
            log_level="critical",
            timeout_graceful_shutdown=2,
        )
    )
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not uv.started:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    host = f"127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}"

    def shutdown() -> None:
        uv.should_exit = True
        thread.join(timeout=15)
        assert not thread.is_alive()

    with httpx.Client(base_url=f"http://{host}", headers={"x-leafgit-token": TOKEN}) as client:
        yield SimpleNamespace(client=client, host=host, repo=sample_git_repo, shutdown=shutdown)
    shutdown()


def test_start_route(web: SimpleNamespace, release: Callable[..., None]) -> None:
    assert web.client.get("/api/vscode/server").json()["installed"] is False
    refused = web.client.post("/api/vscode/start")
    assert refused.status_code == 409 and "lgit vscode install" in refused.json()["detail"]
    vscode_server.install()
    started = web.client.post("/api/vscode/start").json()
    assert started == {"project": "paper", "folder": str(web.repo.resolve())}
    assert (web.repo / "build/.gitignore").read_text() == "*\n"
    pid = vscode_server.running()
    web.client.post("/api/vscode/start")
    assert vscode_server.running() == pid
    web.shutdown()
    assert vscode_server.running() is None  # what the server started stops with it


def test_start_route_needs_the_folder(web: SimpleNamespace) -> None:
    web.repo.rename(web.repo.with_name("moved"))
    assert web.client.post("/api/vscode/start").status_code == 404


def test_server_leaves_another_servers_code_server(web: SimpleNamespace, installed: Path) -> None:
    pid = vscode_server.start()
    web.client.post("/api/vscode/start")
    web.shutdown()
    assert vscode_server.running() == pid


def test_proxy_checks_and_strips_credentials(web: SimpleNamespace, installed: Path) -> None:
    url = f"http://{web.host}/vscode/some%20path?x=1&token={TOKEN}"
    assert httpx.get(f"http://{web.host}/vscode/").status_code == 401
    assert httpx.get(f"http://{web.host}/vscode").status_code == 401
    assert web.client.get("/vscode/").status_code == 503  # not started yet

    web.client.post("/api/vscode/start")
    redirect = web.client.get("/vscode?folder=/p")
    assert redirect.headers["location"] == "/vscode/?folder=/p"
    assert web.client.get("/vscode").headers["location"] == "/vscode/"

    port = web.host.rpartition(":")[2]
    cookie = f"leafgit_token_{port}={TOKEN}; theme=dark; leafgit_token_8765=other"
    seen = httpx.get(url, headers={"cookie": cookie, "authorization": f"Bearer {TOKEN}"}).json()
    assert seen["path"] == "/some path" and seen["query"] == "x=1"
    assert seen["headers"]["cookie"] == "theme=dark" and seen["headers"]["host"] == web.host
    assert not {"authorization", "x-leafgit-token"} & set(seen["headers"])
    assert TOKEN not in json.dumps(seen["headers"])
    assert "LEAFGIT_AUTH_TOKEN" not in seen["env"]

    assert web.client.post("/vscode/p", content=b"abc").json()["body"] == "abc"
    assert web.client.put("/vscode/p", content=iter([b"a", b"b"])).json()["body"] == "ab"
    cross = web.client.post("/vscode/p", headers={"origin": "http://evil.example"})
    assert cross.status_code == 403


def test_proxy_websocket(web: SimpleNamespace, installed: Path) -> None:
    url = f"ws://{web.host}/vscode/ws?reconnectionToken=r&token={TOKEN}"
    with pytest.raises(InvalidStatus):
        connect(f"ws://{web.host}/vscode/ws")
    with pytest.raises(InvalidStatus):
        connect(url, origin="http://evil.example")
    with pytest.raises((InvalidStatus, ConnectionClosed)):
        connect(url).recv()  # not running

    web.client.post("/api/vscode/start")
    cookie = f"leafgit_token_1={TOKEN}; a=b"
    with connect(
        url,
        origin=f"http://{web.host}",
        subprotocols=["vs"],
        additional_headers={"cookie": cookie},
    ) as ws:
        first = json.loads(ws.recv())
        assert first["query"] == "reconnectionToken=r" and first["headers"]["cookie"] == "a=b"
        assert ws.subprotocol == "vs"
        ws.send("text")
        assert ws.recv() == "text"
        ws.send(b"bytes")
        assert ws.recv() == b"bytes"
        ws.send("bye")
        with pytest.raises(ConnectionClosed) as closed:
            ws.recv()
        assert closed.value.rcvd and closed.value.rcvd.code == 4000
    with connect(url) as ws:  # the browser leaves first
        ws.recv()
    web.client.get("/api/vscode/server")
    time.sleep(0.2)


def _tty(monkeypatch: pytest.MonkeyPatch, answer: bool) -> None:
    stdin = SimpleNamespace(isatty=lambda: answer)
    monkeypatch.setattr(cli_vscode, "sys", SimpleNamespace(stdin=stdin))


def test_cli(app_dir: Path, release: Callable[..., None], monkeypatch: pytest.MonkeyPatch) -> None:
    run = CliRunner().invoke
    assert "Not installed" in run(cli, ["vscode", "status"]).output

    _tty(monkeypatch, False)
    refused = run(cli, ["vscode", "install"], input="y\n")
    assert refused.exit_code == 1 and "terminal" in refused.output
    _tty(monkeypatch, True)
    assert run(cli, ["vscode", "install"], input="n\n").exit_code == 1
    assert vscode_server.installed_versions() is None

    assert "Installed" in run(cli, ["vscode", "install"], input="y\n").output
    assert "already installed" in run(cli, ["vscode", "install"]).output
    out = run(cli, ["vscode", "status"]).output
    assert "Not running" in out and "newer" not in out
    monkeypatch.setattr(vscode_server, "EXTENSION_VERSION", "99")
    assert "newer version" in run(cli, ["vscode", "status"]).output

    monkeypatch.setattr(vscode_server, "EXTENSION_SHA256", "0" * 64)
    failed = run(cli, ["vscode", "install"], input="y\n")
    assert failed.exit_code == 1 and "Checksum" in failed.output

    assert "Removed" in run(cli, ["vscode", "remove"], input="y\n").output
    assert "Nothing" in run(cli, ["vscode", "remove"], input="y\n").output

    def broken() -> bool:
        raise OSError("disk")

    monkeypatch.setattr(vscode_server, "remove", broken)
    assert "disk" in run(cli, ["vscode", "remove"], input="y\n").output
