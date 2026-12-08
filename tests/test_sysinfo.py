"""`lgit info` and Settings > Info say what this machine runs."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import __version__, plugins, sysinfo
from leafgit.cli import app
from leafgit.web.app import create_app


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config_dir: Path) -> Path:
    release = tmp_path / "os-release"
    release.write_text('NAME=Fedora\nPRETTY_NAME="Fedora 45"\n', encoding="utf-8")
    container = tmp_path / "containerenv"
    container.write_text('engine="podman"\nname="ai-agents"\n', encoding="utf-8")
    monkeypatch.setattr(sysinfo, "OS_RELEASE", release)
    monkeypatch.setattr(sysinfo, "CONTAINER_ENV", container)
    monkeypatch.setattr(sysinfo.updates, "tex_year", lambda: "2026")
    monkeypatch.setattr(
        sysinfo, "command_version", lambda name, flag: "" if name == "agy" else "1.2.3"
    )
    return tmp_path


def test_collect_lists_versions_and_places(machine: Path, config_dir: Path) -> None:
    info = sysinfo.collect()
    assert (info["leafgit"], info["texlive"], info["toolbox"]) == (__version__, "2026", "ai-agents")
    assert info["system"] == "Fedora 45"
    assert info["tools"]["git"] == "1.2.3" and info["agents"]["agy"] == ""
    assert [p["name"] for p in info["plugins"]] == list(plugins.NAMES)
    assert info["config_dir"] == str(config_dir)
    assert TestClient(create_app(config_dir=config_dir)).get("/api/system/info").json() == info


@pytest.mark.parametrize("updated", [True, False])
def test_info_command(machine: Path, monkeypatch: pytest.MonkeyPatch, updated: bool) -> None:
    monkeypatch.setattr(
        sysinfo.plugins,
        "plugin",
        lambda name: plugins.Plugin(name, "0.9.0", machine, updated),
    )
    output = CliRunner().invoke(app, ["info"]).output
    source = "updated" if updated else "shipped with LeafGit"
    assert f"notebooklm   0.9.0 ({source})" in output
    assert "TeX Live     2026" in output and "agy          -" in output


def test_missing_files_and_programs(tmp_path: Path) -> None:
    assert sysinfo._setting(tmp_path / "absent", "name") == ""
    empty = tmp_path / "empty"
    empty.write_text("x=1\n", encoding="utf-8")
    assert sysinfo._setting(empty, "name") == ""
    assert sysinfo.command_version("/nonexistent", "--version") == ""
    assert sysinfo.command_version("false", "--version") == ""
    assert sysinfo.command_version("git", "--version").startswith("2.")
