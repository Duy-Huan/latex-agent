"""`/api/hosts` and the project picker, with a fake `leafgit.remote` (no SSH, no network)."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit import __version__
from leafgit.desktop import DesktopError
from leafgit.registry import ProjectRegistry
from leafgit.web.app import create_app


@dataclass
class Remote:
    name: str
    address: str
    user: str
    network: str
    toolbox: str = "ai-agents"
    port: int = 8801


class RemoteError(RuntimeError):
    pass


class FakeRemote(ModuleType):
    """The interface of section 12 of docs/plans/REMOTE_SSH.md."""

    Remote = Remote
    RemoteError = RemoteError

    def __init__(self) -> None:
        super().__init__("leafgit.remote")
        self.remotes = {"home-pc": Remote("home-pc", "100.1.2.3", "an", "tailscale")}
        self.broken: set[str] = set()
        self.lost: set[str] = set()  # servers whose tunnel dropped
        self.calls: list[tuple[Any, ...]] = []

    def list_remotes(self, config_dir: Path) -> list[Remote]:
        return list(self.remotes.values())

    def add_remote(
        self,
        config_dir: Path,
        name: str,
        address: str,
        user: str,
        network: str = "manual",
        toolbox: str = "ai-agents",
    ) -> Remote:
        if name in self.remotes:
            raise RemoteError("That name is taken.")
        self.remotes[name] = Remote(name, address, user, network, toolbox, 8802)
        return self.remotes[name]

    def remove_remote(self, config_dir: Path, name: str) -> None:
        self.calls.append(("remove", name))
        self.remotes.pop(name, None)

    def get_remote(self, config_dir: Path, name: str) -> Remote:
        if name not in self.remotes:
            raise RemoteError(f"No server '{name}'.")
        return self.remotes[name]

    def dropped(self, config_dir: Path, name: str) -> bool:
        return name in self.lost

    def reconnect(self, config_dir: Path, name: str) -> bool:
        return False

    def scan(self) -> list[dict[str, Any]]:
        return [{"network": "zerotier", "name": "", "address": "10.1.1.2", "ssh": "needs key"}]

    def connect(self, config_dir: Path, name: str) -> dict[str, Any]:
        if name not in self.remotes:
            raise RemoteError(f"No server '{name}'.")
        return {"url": f"http://127.0.0.1:{self.remotes[name].port}"}

    def disconnect(self, config_dir: Path, name: str) -> None:
        self.calls.append(("disconnect", name))

    def status(self, config_dir: Path, name: str) -> dict[str, Any]:
        if name in self.broken:
            raise RemoteError("SSH failed.")
        url = f"http://127.0.0.1:{self.remotes[name].port}"
        return {"connected": True, "url": url, "version": "1.10.0", "error": ""}

    def remote_projects(self, config_dir: Path, name: str) -> list[dict[str, Any]]:
        return [{"name": "journal", "path": "/home/an/journal", "branch": "main", "changes": 0}]


@pytest.fixture
def fake_remote(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeRemote]:
    fake = FakeRemote()
    monkeypatch.setitem(sys.modules, "leafgit.remote", fake)
    yield fake


@pytest.fixture
def client(config_dir: Path, fake_remote: FakeRemote) -> TestClient:
    return TestClient(create_app(config_dir=config_dir), base_url="http://127.0.0.1:8765")


def test_lists_local_and_server_projects(
    client: TestClient,
    config_dir: Path,
    sample_git_repo: Path,
    tmp_path: Path,
    fake_remote: FakeRemote,
) -> None:
    registry = ProjectRegistry(config_dir=config_dir)
    registry.add_project("paper", sample_git_repo, "local_only")
    registry.add_project("gone", tmp_path / "moved", "local_only")
    (sample_git_repo / "new.tex").write_text("x", encoding="utf-8")
    fake_remote.remotes["lab"] = Remote("lab", "10.0.0.5", "an", "zerotier", port=8802)
    fake_remote.broken.add("lab")

    data = client.get("/api/hosts").json()

    assert data["here"] == "local"
    assert data["local"]["url"] == "http://127.0.0.1:8765"
    assert data["local"]["version"] == __version__
    gone, paper = data["local"]["projects"]
    assert (paper["branch"], paper["changes"], paper["active"]) == ("main", 1, True)
    assert (gone["branch"], gone["changes"], gone["active"]) == ("", None, False)
    home, lab = data["remotes"]
    assert home["name"] == "home-pc" and home["connected"]
    assert home["projects"][0]["name"] == "journal"
    assert lab == {
        "name": "lab",
        "address": "10.0.0.5",
        "user": "an",
        "network": "zerotier",
        "toolbox": "ai-agents",
        "port": 8802,
        "connected": False,
        "error": "SSH failed.",
        "projects": [],
    }


def test_manages_servers(client: TestClient, fake_remote: FakeRemote) -> None:
    assert client.post("/api/hosts/scan").json()["found"][0]["address"] == "10.1.1.2"

    body = {"name": "lab", "address": "10.0.0.5", "user": "an"}
    added = client.post("/api/hosts", json=body)
    assert added.status_code == 201
    assert (added.json()["network"], added.json()["toolbox"]) == ("manual", "ai-agents")
    assert client.post("/api/hosts", json=body).json() == {"detail": "That name is taken."}
    assert client.post("/api/hosts", json={**body, "name": "local"}).status_code == 400
    assert client.post("/api/hosts", json={**body, "network": "wifi"}).status_code == 422

    assert client.post("/api/hosts/lab/connect").json() == {"url": "http://127.0.0.1:8802"}
    assert client.post("/api/hosts/nope/connect").status_code == 400
    assert client.post("/api/hosts/lab/disconnect").json() == {"name": "lab"}
    assert client.delete("/api/hosts/lab").json() == {"name": "lab"}
    assert fake_remote.calls == [("disconnect", "lab"), ("remove", "lab")]


def test_other_sites_cannot_manage_servers(client: TestClient, fake_remote: FakeRemote) -> None:
    res = client.post("/api/hosts/home-pc/disconnect", headers={"origin": "http://evil.example"})
    assert res.status_code == 403
    assert fake_remote.calls == []


PAGE = (Path(__file__).parents[1] / "leafgit/web/static/index.html").read_text(encoding="utf-8")


def test_picker_escapes_what_comes_from_the_network() -> None:
    start = PAGE.index("// ── Servers: this machine's projects")
    script = PAGE[start : PAGE.index("// ── Project file tree", start)]
    for value in ("name", "address", "user", "error", "version", "branch", "path", "os", "ssh"):
        for owner in ("host", "p", "f"):
            assert f"${{{owner}.{value}}}" not in script.replace("SERVER: ${hostsData.here}", ""), (
                f"{owner}.{value} is not escaped"
            )
    # Only another page of this computer may pick the project through the address bar.
    assert "if (!LOOPBACK_URL.test(from)) return;" in script


def test_signing_a_server_in_from_this_computer(
    config_dir: Path, monkeypatch: pytest.MonkeyPatch, fake_remote: FakeRemote
) -> None:
    from leafgit.desktop import Desktop

    started: list[tuple[str, str]] = []

    def start(self: Desktop, provider: str, server: str) -> None:
        if started:
            raise DesktopError("This is already in progress.")
        started.append((provider, server))

    monkeypatch.setattr(Desktop, "start_server_login", start)
    client = TestClient(create_app(config_dir=config_dir))
    path = "/api/hosts/home-pc/login/overleaf"
    assert client.post(path, headers={"origin": "http://evil.example"}).status_code == 403
    assert client.post(path, headers={"host": "evil.example"}).status_code == 403
    assert started == []
    assert client.post(path).status_code == 202 and started == [("overleaf", "home-pc")]
    assert client.post(path).status_code == 503
    Desktop(config_dir).set_status("login-overleaf-home-pc", "waiting", "Sign in")
    assert client.get(path).json()["state"] == "waiting"
    assert client.post("/api/hosts/home-pc/login/github").status_code == 422
    assert client.post("/api/hosts/nope/login/overleaf").status_code == 400
    assert client.get("/api/hosts/nope/login/overleaf").status_code == 400
