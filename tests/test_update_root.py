"""The helper that installs a release as root (packaging/leafgit_update_root.py)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[1] / "packaging" / "leafgit_update_root.py"
_spec = importlib.util.spec_from_file_location("leafgit_update_root", _PATH)
assert _spec is not None and _spec.loader is not None
root = importlib.util.module_from_spec(_spec)
sys.modules["leafgit_update_root"] = root
_spec.loader.exec_module(root)

PACKAGE = b"fake rpm"
URL = root.DOWNLOADS + "v1.7.1/leafgit-1.7.1-1.noarch.rpm"


class Host:
    """What GitHub, rpm and dnf answer."""

    def __init__(self) -> None:
        self.asset: dict[str, Any] = {
            "name": "leafgit-1.7.1-1.noarch.rpm",
            "browser_download_url": URL,
            "digest": "sha256:" + hashlib.sha256(PACKAGE).hexdigest(),
        }
        self.tag = "v1.7.1"
        self.installed = "1.7.0"
        self.header = "leafgit 1.7.1 noarch"
        self.dnf = 0
        self.commands: list[list[str]] = []

    def fetch(self, url: str) -> bytes:
        if url == root.API:
            return json.dumps(
                {"tag_name": self.tag, "assets": [{"name": "x"}, self.asset]}
            ).encode()
        assert url == URL
        return PACKAGE

    def run(self, cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(cmd)
        if cmd[:2] == [root.RPM, "-q"]:
            code = 0 if self.installed else 1
            return subprocess.CompletedProcess(cmd, code, self.installed, "")
        if cmd[:2] == [root.RPM, "-qp"]:
            return subprocess.CompletedProcess(cmd, 0, self.header, "")
        assert cmd[:3] == [root.DNF, "install", "-y"]
        assert Path(cmd[3]).read_bytes() == PACKAGE
        return subprocess.CompletedProcess(cmd, self.dnf, "", "dnf says no")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Host:
    host = Host()
    monkeypatch.setattr(root, "fetch", host.fetch)
    monkeypatch.setattr(root.subprocess, "run", host.run)
    monkeypatch.setattr(root.os, "geteuid", lambda: 0)
    return host


def test_installs_the_newer_release(fake: Host, capsys: pytest.CaptureFixture[str]) -> None:
    assert root.main(["helper"]) == 0
    assert capsys.readouterr().out.strip() == "1.7.1"
    assert fake.commands[-1][:3] == [root.DNF, "install", "-y"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"installed": ""}, "not installed from its RPM"),
        ({"installed": "1.7.1"}, "already the newest"),
        ({"installed": "1.8.0"}, "already the newest"),
        ({"tag": "latest"}, "Unexpected version"),
        ({"tag": "v1.7.2"}, "has no leafgit-1.7.2"),
        ({"header": "evil 1.7.1 noarch"}, "not the LeafGit package"),
        ({"dnf": 1}, "dnf says no"),
    ],
)
def test_refuses(
    fake: Host, capsys: pytest.CaptureFixture[str], change: dict[str, Any], message: str
) -> None:
    for name, value in change.items():
        setattr(fake, name, value)
    assert root.main(["helper"]) == 1
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("browser_download_url", "https://example.com/x.rpm", "no usable address"),
        ("digest", None, "no usable address"),
        ("digest", "sha256:" + "0" * 64, "does not match its checksum"),
    ],
)
def test_refuses_a_doubtful_asset(
    fake: Host, capsys: pytest.CaptureFixture[str], field: str, value: Any, message: str
) -> None:
    fake.asset[field] = value
    assert root.main(["helper"]) == 1
    assert message in capsys.readouterr().err
    assert not any(c[0] == root.DNF for c in fake.commands)


def test_takes_no_arguments_and_needs_root(
    fake: Host, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert root.main(["helper", "/tmp/evil.rpm"]) == 1
    monkeypatch.setattr(root.os, "geteuid", lambda: 1000)
    assert root.main(["helper"]) == 1
    assert fake.commands == []
    assert "takes no arguments" in capsys.readouterr().err


def test_fetch_limits_the_size(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self, limit: int) -> bytes:
            return b"x" * limit

    monkeypatch.setattr(root.urllib.request, "urlopen", lambda url, timeout: Response())
    monkeypatch.setattr(root, "MAX_BYTES", 8)
    with pytest.raises(root.UpdateError, match="larger"):
        root.fetch("https://github.com/x")
    monkeypatch.setattr(Response, "read", lambda self, limit: b"ok")
    assert root.fetch("https://github.com/x") == b"ok"
