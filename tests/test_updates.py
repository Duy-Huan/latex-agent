"""Finding a release and installing its RPM with dnf; and what the Web UI is told."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import __version__, server, updates
from leafgit.cli import app as cli_app
from leafgit.desktop import Desktop
from leafgit.web.app import create_app

runner = CliRunner()
RPM = b"not really an rpm"
NEWER = "99.0.0"


@pytest.fixture(autouse=True)
def tex(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What dnf says about TeX Live."""
    state: dict[str, Any] = {"pending": 0}
    monkeypatch.setattr(updates, "tex_year", lambda: "2026")
    monkeypatch.setattr(updates, "tex_pending", lambda refresh=False: state["pending"])
    return state


def _release(version: str, digest: str | None = None) -> bytes:
    digest = digest or hashlib.sha256(RPM).hexdigest()
    return json.dumps(
        {
            "tag_name": f"v{version}",
            "html_url": f"https://github.com/Duy-Huan/leafgit/releases/tag/v{version}",
            "assets": [{"name": updates.rpm_name(version), "digest": f"sha256:{digest}"}],
        }
    ).encode()


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch, config_dir: Path) -> dict[str, Any]:
    answers: dict[str, Any] = {"api": _release(NEWER), "rpm": RPM}

    def urlopen(request: Any, timeout: float) -> io.BytesIO:
        address = getattr(request, "full_url", request)
        data = answers["api" if address == updates.RELEASE_API else "rpm"]
        if isinstance(data, Exception):
            raise data
        return io.BytesIO(data)

    monkeypatch.setattr(updates.urllib.request, "urlopen", urlopen)
    return answers


def test_check_records_what_it_found(github: dict[str, Any], config_dir: Path) -> None:
    assert updates.check(config_dir) is True
    found = Desktop(config_dir).status("version")
    assert (found["latest"], found["available"]) == (NEWER, True)
    github["api"] = _release(__version__)
    assert updates.check(config_dir) is False
    for broken in (OSError("offline"), b"[]", _release("one.two")):
        github["api"] = broken
        assert updates.check(config_dir) is False
        assert Desktop(config_dir).status("version")["state"] == "error"


def test_download_only_keeps_the_released_file(github: dict[str, Any], tmp_path: Path) -> None:
    digest = hashlib.sha256(RPM).hexdigest()
    assert updates.download(NEWER, digest, tmp_path).read_bytes() == RPM
    with pytest.raises(updates.UpdateError, match="no checksum"):
        updates.download(NEWER, "", tmp_path)
    github["rpm"] = b"something else"
    with pytest.raises(updates.UpdateError, match="does not match"):
        updates.download(NEWER, digest, tmp_path)
    github["rpm"] = OSError("reset")
    with pytest.raises(updates.UpdateError, match="Download failed"):
        updates.download(NEWER, digest, tmp_path)


class _Tty:
    def __init__(self, tty: bool) -> None:
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


def test_update(github: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[str] = []
    with pytest.raises(updates.UpdateError, match="development checkout"):
        updates.update(said.append)

    monkeypatch.setattr(server, "is_installed", lambda: True)
    monkeypatch.setattr(updates.sys, "stdin", _Tty(False))
    with pytest.raises(updates.UpdateError, match="in a terminal"):
        updates.update(said.append)

    monkeypatch.setattr(updates.sys, "stdin", _Tty(True))
    stopped: list[bool] = []
    monkeypatch.setattr(server, "running", lambda: {"pid": 1, "port": 9000})
    monkeypatch.setattr(server, "down", lambda: stopped.append(True))
    calls: list[list[str]] = []
    code = {"dnf": 0}

    class Done:
        def __init__(self, returncode: int) -> None:
            self.returncode = returncode

    def run(cmd: list[str], check: bool) -> Done:
        calls.append(cmd)
        if cmd[0] == "sudo":
            assert Path(cmd[-1]).read_bytes() == RPM
        return Done(code["dnf"])

    monkeypatch.setattr(updates.subprocess, "run", run)
    updates.update(said.append)
    assert calls[0][:3] == ["sudo", "dnf", "install"]
    assert calls[1] == ["/usr/bin/lgit", "up", "--port", "9000"]
    assert said[-2] == f"Updated to {NEWER}."

    code["dnf"] = 1
    monkeypatch.setattr(server, "running", lambda: None)
    with pytest.raises(updates.UpdateError, match="did not install"):
        updates.update(said.append)

    github["api"] = _release(__version__)
    updates.update(said.append)
    assert "newest version" in said[-2]
    assert said[-1] == "TeX Live 2026 packages are up to date."


def test_update_tex(monkeypatch: pytest.MonkeyPatch, tex: dict[str, Any]) -> None:
    said: list[str] = []
    calls: list[list[str]] = []
    code = {"dnf": 0}

    def run(cmd: list[str], check: bool) -> Any:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code["dnf"])

    monkeypatch.setattr(updates.subprocess, "run", run)
    tex["pending"] = None
    updates.update_tex(said.append)
    assert "Could not check" in said[-1]

    tex["pending"] = 3
    monkeypatch.setattr(updates.sys, "stdin", _Tty(False))
    with pytest.raises(updates.UpdateError, match="in a terminal"):
        updates.update_tex(said.append)
    assert calls == []

    monkeypatch.setattr(updates.sys, "stdin", _Tty(True))
    updates.update_tex(said.append)
    assert calls == [["sudo", "dnf", "upgrade", "--refresh", "texlive*"]]
    assert said[-1] == "TeX Live 2026 packages updated."
    code["dnf"] = 1
    with pytest.raises(updates.UpdateError, match="did not update TeX Live"):
        updates.update_tex(said.append)


def test_cli_update(github: dict[str, Any]) -> None:
    res = runner.invoke(cli_app, ["update", "--check"])
    assert f"newest release {NEWER}" in res.output
    assert "TeX Live 2026: 0 package update(s)." in res.output
    res = runner.invoke(cli_app, ["update"])
    assert res.exit_code == 1
    assert "development checkout" in res.output


def test_update_api(
    github: dict[str, Any], config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(config_dir=config_dir))
    body = client.get("/api/system/update").json()
    assert (body["version"], body["managed"]) == (__version__, False)
    assert client.post("/api/system/update/check").json() == {"available": True}

    monkeypatch.setattr(server, "is_installed", lambda: True)
    checked: list[Path] = []
    monkeypatch.setattr(updates, "check", checked.append)
    assert client.get("/api/system/update").json()["managed"] is True
    assert checked == []  # asked a moment ago
    monkeypatch.setattr(updates, "CHECK_EVERY", -1)
    client.get("/api/system/update")
    for _ in range(500):
        if checked:
            break
        time.sleep(0.01)
    assert checked == [config_dir]


def test_machine_name_and_role(config_dir: Path) -> None:
    client = TestClient(create_app(config_dir=config_dir))
    saved = client.post("/api/system/node", json={"device_name": "lap", "node_role": "secondary"})
    assert saved.json() == {"device_name": "lap", "node_role": "secondary"}
    assert client.get("/api/system/node").json() == saved.json()


def test_result_from_before_an_update_is_checked_again(
    github: dict[str, Any], config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "is_installed", lambda: True)
    Desktop(config_dir).set_status("version", "success", "", latest="0.1.0", available=False)
    checked: list[Path] = []
    monkeypatch.setattr(updates, "check", checked.append)
    TestClient(create_app(config_dir=config_dir)).get("/api/system/update")
    for _ in range(500):
        if checked:
            break
        time.sleep(0.01)
    assert checked == [config_dir]
