"""The overleaf and notebooklm plugins: which copy runs, and updating from their projects."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from leafgit import plugins, updates
from leafgit.cli import app

OLD_SHA, NEW_SHA = "a" * 40, "b" * 40
PATCHER = "import sys, pathlib\np = pathlib.Path(sys.argv[1]) / 'patched'\np.write_text('yes')\n"


def _write(folder: Path, info: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plugin.json").write_text(json.dumps(info), encoding="utf-8")


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A package with both plugins, and sudo faked as plain commands."""
    bundled = tmp_path / "usr"
    monkeypatch.setattr(plugins, "BUNDLED", bundled)
    monkeypatch.setattr(plugins, "UPDATED", tmp_path / "var")
    _write(bundled / "notebooklm", {"version": "0.8.7"})
    _write(bundled / "overleaf", {"version": OLD_SHA})
    (bundled / "overleaf" / "patch.py").write_text(PATCHER, encoding="utf-8")
    cli = bundled / "overleaf" / "overleaf-cli"
    (cli / "node_modules" / "ws").mkdir(parents=True)
    (cli / "package.json").write_text('{"dependencies": {"ws": "1"}}', encoding="utf-8")
    return tmp_path


class Net:
    """PyPI and GitHub."""

    def __init__(self) -> None:
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as z:
            z.writestr("notebooklm/__init__.py", "")
            z.writestr(
                "notebooklm/notebooklm_cli.py",
                "import sys\ndef main():\n    print('NotebookLM CLI, version 0.9.0 -n')\n",
            )
        self.wheel = wheel.getvalue()
        self.version = "0.9.0"
        self.sha = NEW_SHA
        self.tarball = self.tar({"ws": "1"})
        self.broken: Exception | None = None
        self.api: bytes | None = None

    @staticmethod
    def tar(dependencies: dict[str, str]) -> bytes:
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as archive:
            for name, text in (
                ("repo/package.json", json.dumps({"dependencies": dependencies})),
                ("repo/bin/overleaf.mjs", "// cli"),
            ):
                info = tarfile.TarInfo(name)
                info.size = len(text.encode())
                archive.addfile(info, io.BytesIO(text.encode()))
        return out.getvalue()

    def urlopen(self, request: Any, timeout: float) -> io.BytesIO:
        url = request.full_url
        if self.broken:
            raise self.broken
        if url == plugins.PYPI:
            return io.BytesIO(self.api or self.pypi())
        if "api.github.com" in url:
            return io.BytesIO(self.api or json.dumps({"sha": self.sha}).encode())
        return io.BytesIO(self.tarball if "codeload" in url else self.wheel)

    def pypi(self, digest: str | None = None, host: str = "files.pythonhosted.org") -> bytes:
        wheel = {
            "filename": f"notebooklm_py-{self.version}-py3-none-any.whl",
            "url": f"https://{host}/x.whl",
            "digests": {"sha256": digest or hashlib.sha256(self.wheel).hexdigest()},
        }
        return json.dumps({"info": {"version": self.version}, "urls": [wheel]}).encode()


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> Net:
    fake = Net()
    monkeypatch.setattr(plugins.urllib.request, "urlopen", fake.urlopen)
    return fake


@pytest.fixture
def system(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """sudo runs without root; node answers as the CLI does without a sign-in."""
    state: dict[str, Any] = {"sudo": 0, "node": "Not authenticated", "calls": [], "tty": True}
    real = subprocess.run

    def run(cmd: list[str], **kwargs: Any) -> Any:
        state["calls"].append(cmd)
        if cmd[0] == "sudo":
            if state["sudo"]:
                return subprocess.CompletedProcess(cmd, state["sudo"])
            return real(cmd[1:], **kwargs)
        if cmd[0] == "node":
            return subprocess.CompletedProcess(cmd, 1, state["node"], "")
        return real(cmd, **kwargs)

    monkeypatch.setattr(plugins.subprocess, "run", run)

    class Tty:
        def isatty(self) -> bool:
            return bool(state["tty"])

    # Not the real sys.stdin: the CLI runner replaces that one.
    fake_sys = SimpleNamespace(stdin=Tty(), executable=sys.executable)
    monkeypatch.setattr(plugins, "sys", fake_sys)
    return state


def yes(_: str) -> bool:
    return True


def test_which_copy_runs(installed: Path) -> None:
    assert (plugins.plugin("notebooklm").version, plugins.plugin("notebooklm").updated) == (
        "0.8.7",
        False,
    )
    _write(plugins.UPDATED / "notebooklm", {"version": "0.10.0"})
    assert plugins.plugin("notebooklm").folder == plugins.UPDATED / "notebooklm"
    _write(plugins.BUNDLED / "notebooklm", {"version": "0.11.0"})  # a newer LeafGit
    assert plugins.plugin("notebooklm").version == "0.11.0"

    good = {"version": NEW_SHA, "base": OLD_SHA, "patch": plugins._patch_digest()}
    _write(plugins.UPDATED / "overleaf", good)
    assert plugins.plugin("overleaf").updated is True
    (plugins.BUNDLED / "overleaf" / "patch.py").write_text("# newer fixes", encoding="utf-8")
    assert plugins.plugin("overleaf").updated is False
    with pytest.raises(plugins.PluginError, match="Unknown plugin"):
        plugins.plugin("../etc")


def test_development_checkout_has_no_plugins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plugins, "BUNDLED", tmp_path)
    assert plugins._patch_digest() == "" and plugins.report() == []
    with pytest.raises(plugins.PluginError, match="installed package"):
        plugins.update("overleaf", print, yes)
    output = CliRunner().invoke(app, ["plugin", "list"]).output
    assert output.count("not packaged") == 2


def test_update_both_and_reset(installed: Path, net: Net, system: dict[str, Any]) -> None:
    said: list[str] = []
    asked: list[str] = []

    def agree(question: str) -> bool:
        asked.append(question)
        return True

    for name in plugins.NAMES:
        plugins.update(name, said.append, agree)
    assert all("not reviewed by LeafGit" in q for q in asked)
    assert f"overleaf is now {'b' * 12}." in said and "notebooklm is now 0.9.0." in said
    found = plugins.plugin("notebooklm")
    assert (found.version, found.updated) == ("0.9.0", True)
    assert (found.folder / "vendor" / "notebooklm" / "notebooklm_cli.py").is_file()
    overleaf = plugins.plugin("overleaf")
    assert overleaf.updated and (overleaf.folder / "overleaf-cli" / "patched").is_file()
    assert (overleaf.folder / "overleaf-cli" / "node_modules" / "ws").is_dir()

    for name in plugins.NAMES:
        plugins.update(name, said.append, agree)
    assert "up to date" in said[-1] and len(asked) == 2

    plugins.reset("overleaf")
    assert plugins.plugin("overleaf").updated is False
    with pytest.raises(plugins.PluginError):
        plugins.reset("..")


def test_nothing_changes_without_consent_or_terminal(
    installed: Path, net: Net, system: dict[str, Any]
) -> None:
    said: list[str] = []
    for name in plugins.NAMES:
        plugins.update(name, said.append, lambda _: False)
        assert "stays at" in said[-1]
    assert system["calls"] == []  # nothing downloaded was run, and nothing used sudo
    system["tty"] = False
    with pytest.raises(plugins.PluginError, match="terminal"):
        plugins.update("notebooklm", said.append, yes)
    system["tty"], system["sudo"] = True, 1
    with pytest.raises(plugins.PluginError, match="not changed"):
        plugins.update("notebooklm", said.append, yes)
    assert plugins.plugin("notebooklm").updated is False


@pytest.mark.parametrize(
    ("name", "break_it", "message"),
    [
        ("notebooklm", {"api": "digest"}, "does not match"),
        ("notebooklm", {"api": "host"}, "Unexpected answer"),
        ("notebooklm", {"api": b"{}"}, "Unexpected answer"),
        ("notebooklm", {"version": "0.9.9"}, "does not run here"),
        ("notebooklm", {"wheel": b"not a zip"}, "Could not unpack"),
        ("overleaf", {"api": b'{"sha": "main"}'}, "Unexpected answer"),
        ("overleaf", {"tarball": Net.tar({"ws": "2"})}, "other libraries"),
        ("overleaf", {"tarball": b"not a tarball"}, "Could not unpack"),
        ("overleaf", {"broken": OSError("offline")}, "Download failed"),
    ],
)
def test_bad_downloads_are_refused(
    installed: Path,
    net: Net,
    system: dict[str, Any],
    name: str,
    break_it: dict[str, Any],
    message: str,
) -> None:
    for key, value in break_it.items():
        if value == "digest":
            value = net.pypi(digest="0" * 64)
        elif value == "host":
            value = net.pypi(host="example.org")
        setattr(net, key, value)
        if key == "wheel":
            net.api = net.pypi()
    with pytest.raises(plugins.PluginError, match=message):
        plugins.update(name, lambda _: None, yes)
    assert not plugins.UPDATED.exists()


def test_new_overleaf_that_cannot_be_used(
    installed: Path, net: Net, system: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    system["node"] = "SyntaxError"
    with pytest.raises(plugins.PluginError, match="does not run here"):
        plugins.update("overleaf", lambda _: None, yes)
    (plugins.BUNDLED / "overleaf" / "patch.py").write_text("raise SystemExit(1)", encoding="utf-8")
    with pytest.raises(plugins.PluginError, match="changed too much"):
        plugins.update("overleaf", lambda _: None, yes)

    monkeypatch.setattr(plugins, "MAX_DOWNLOAD", 3)
    with pytest.raises(plugins.PluginError, match="too large"):
        plugins.latest("overleaf")


def test_a_tool_that_cannot_start(tmp_path: Path) -> None:
    with pytest.raises(plugins.PluginError, match="does not run"):
        plugins._run(["/nonexistent"], tmp_path)


def test_cli_report_and_update(
    installed: Path, net: Net, system: dict[str, Any], config_dir: Path
) -> None:
    runner = CliRunner()
    assert (
        "notebooklm 0.8.7 (shipped with LeafGit)" in runner.invoke(app, ["plugin", "list"]).output
    )
    rows = plugins.report()
    assert [(r["name"], r["available"]) for r in rows] == [("overleaf", True), ("notebooklm", True)]

    result = runner.invoke(app, ["plugin", "update", "notebooklm"], input="y\n")
    assert result.exit_code == 0, result.output
    assert "updated from its project" in runner.invoke(app, ["plugin", "list"]).output
    assert runner.invoke(app, ["plugin", "reset", "notebooklm"]).exit_code == 0
    assert runner.invoke(app, ["plugin", "reset", "nope"]).exit_code == 1

    net.broken = OSError("offline")
    assert [r["latest"] for r in plugins.report()] == ["", ""]
    result = runner.invoke(app, ["plugin", "update"])
    assert result.exit_code == 1 and result.output.count("Download failed") == 2


def test_update_command_offers_plugins(
    installed: Path, net: Net, system: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(updates.server, "is_installed", lambda: True)
    monkeypatch.setattr(updates, "_update_leafgit", lambda say: None)
    monkeypatch.setattr(updates, "tex_pending", lambda refresh=False: 0)
    said: list[str] = []
    updates.update(said.append, True, lambda _: False)
    assert [s for s in said if "stays at" in s] != []
    said.clear()
    updates.update(said.append, False, None)
    assert said == []

    monkeypatch.setattr(updates, "latest_release", lambda: ("1.0.0", "", ""))
    output = CliRunner().invoke(app, ["update", "--check"]).output
    assert "notebooklm 0.8.7, newest 0.9.0." in output
    assert (
        "newest"
        not in CliRunner()
        .invoke(app, ["update", "--check", "--no-plugins"])
        .output.split("TeX")[-1]
    )


def test_downloaded_code_gets_no_terminal(tmp_path: Path) -> None:
    code = "import os, sys; print(repr(sys.stdin.read()), os.getsid(0) == os.getpid())"
    assert plugins._run([sys.executable, "-c", code], tmp_path).split() == ["''", "True"]
