"""Picking and locking a paper's Overleaf project and NotebookLM notebook."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import cli, links
from leafgit.auth_manager import AuthManager
from leafgit.mcp_server import MCP_TOOL_FUNCTIONS, write_latex_file
from leafgit.notebooklm_bridge import NotebookLMBridge, NotebookLMError
from leafgit.overleaf_wrapper import OverleafClient, OverleafCommandError
from leafgit.registry import ProjectRegistry
from leafgit.sync_engine import OVERLEAF_BRANCH
from leafgit.web.app import create_app

PROJECTS = [{"_id": "ol_a", "name": "Paper A"}, {"_id": "ol_b", "name": "Paper [B]"}]
NOTEBOOKS = [{"id": "nb_1", "title": "Reading list"}, {"id": "nb_2", "title": "Other"}]


@pytest.fixture
def account(monkeypatch: pytest.MonkeyPatch, config_dir: Path, sample_git_repo: Path) -> Path:
    """A registered, unlinked paper and a signed-in account with two of each."""
    monkeypatch.setattr(OverleafClient, "list_projects", lambda self: PROJECTS)
    monkeypatch.setattr(
        NotebookLMBridge,
        "_run_cli",
        lambda self, args, timeout=60: json.dumps({"notebooks": NOTEBOOKS}),
    )
    ProjectRegistry().add_project("paper", sample_git_repo, "local_only")
    return sample_git_repo


def _linked() -> dict[str, dict[str, Any]]:
    return links.current(ProjectRegistry().get_project("paper"))


def test_linking_locks_the_choice(account: Path) -> None:
    reg = ProjectRegistry()
    assert not _linked()["overleaf"]["id"] and not _linked()["notebooklm"]["id"]

    links.link(reg, "paper", "overleaf", "ol_a")
    links.link(reg, None, "notebooklm", "nb_1")

    assert _linked() == {
        "overleaf": {"id": "ol_a", "title": "Paper A", "locked": True},
        "notebooklm": {"id": "nb_1", "title": "Reading list", "locked": True},
    }
    assert links.choices(reg, "overleaf")[0]["linked_to"] == ["paper"]
    assert links.choices(reg, "notebooklm")[0]["linked_to"] == ["paper"]
    for service, other in (("overleaf", "ol_b"), ("notebooklm", "nb_2")):
        with pytest.raises(links.LinkError, match="locked to"):
            links.link(reg, "paper", service, other)
    with pytest.raises(ValueError, match="locked to notebook"):
        NotebookLMBridge(account).bind_notebook("nb_2")
    links.link(reg, "paper", "overleaf", "ol_a")  # the same one again is harmless

    links.unlock(reg, "paper", "notebooklm")
    links.link(reg, "paper", "notebooklm", "nb_2")
    assert _linked()["notebooklm"] == {"id": "nb_2", "title": "Other", "locked": True}


def test_only_existing_ones_can_be_linked(account: Path) -> None:
    reg = ProjectRegistry()
    with pytest.raises(links.LinkError, match="never creates"):
        links.link(reg, "paper", "overleaf", "made-up")
    with pytest.raises(links.LinkError, match="never creates"):
        links.link(reg, "paper", "notebooklm", "made-up")
    with pytest.raises(links.LinkError, match="Unknown service"):
        links.choices(reg, "dropbox")
    reg.add_project("gone", account / "nowhere", "local_only")
    assert links.current(reg.get_project("gone"))["notebooklm"]["id"] == ""
    with pytest.raises(links.LinkError, match="not available"):
        links.link(reg, "gone", "overleaf", "ol_a")


def test_changing_the_overleaf_project_forgets_the_old_merge_base(account: Path) -> None:
    reg = ProjectRegistry()
    links.link(reg, "paper", "overleaf", "ol_a")
    state = account / ".leafgit" / "sync_state.json"
    state.parent.mkdir(exist_ok=True)
    state.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "branch", OVERLEAF_BRANCH], cwd=account, check=True)

    links.unlock(reg, "paper", "overleaf")
    links.link(reg, "paper", "overleaf", "ol_b")

    assert not state.exists()
    branches = subprocess.run(
        ["git", "branch"], cwd=account, check=True, capture_output=True, text=True
    ).stdout
    assert OVERLEAF_BRANCH not in branches


def test_agents_cannot_link(account: Path) -> None:
    assert "notebooklm_bind" not in MCP_TOOL_FUNCTIONS
    with pytest.raises(ValueError, match="author's choice"):
        write_latex_file(".paper_materials/notebooklm_config.json", "{}", "paper")
    runner = CliRunner()
    for args in (["link", "overleaf", "ol_a"], ["unlock", "overleaf"], ["nlm", "bind", "nb_1"]):
        result = runner.invoke(cli.app, args)
        assert result.exit_code == 1 and "Only the author" in result.stdout, args
    assert not _linked()["overleaf"]["id"]


def test_the_author_picks_from_a_list_in_a_terminal(
    account: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "_require_person", lambda: None)
    runner = CliRunner()

    assert runner.invoke(cli.app, ["link", "overleaf"], input="9\n").exit_code == 1
    picked = runner.invoke(cli.app, ["link", "overleaf"], input="2\n")
    assert picked.exit_code == 0 and "Paper [B]" in picked.stdout, picked.stdout
    assert runner.invoke(cli.app, ["link", "notebooklm", "nb_1"]).exit_code == 0
    refused = runner.invoke(cli.app, ["link", "notebooklm", "nb_2"])
    assert refused.exit_code == 1 and "locked" in refused.stdout

    listed = runner.invoke(cli.app, ["overleaf", "list"])
    assert "Paper [B]" in listed.stdout and "paper" in listed.stdout
    as_json = runner.invoke(cli.app, ["nlm", "list", "--json"])
    assert json.loads(as_json.stdout)[0]["linked_to"] == ["paper"]
    row = json.loads(runner.invoke(cli.app, ["ps", "--json"]).stdout)[0]
    assert row["overleaf_name"] == "Paper [B]" and row["notebook_locked"] is True
    assert "(locked)" in runner.invoke(cli.app, ["ps"], env={"COLUMNS": "200"}).stdout

    assert runner.invoke(cli.app, ["unlock", "overleaf"], input="no\n").exit_code == 1
    assert _linked()["overleaf"]["locked"]
    assert runner.invoke(cli.app, ["unlock", "overleaf"], input="paper\n").exit_code == 0
    assert not _linked()["overleaf"]["locked"]


def test_require_person_accepts_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
    cli._require_person()


def test_web_api_lists_links_and_unlocks(
    account: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(config_dir=config_dir))

    shown = client.get("/api/links/overleaf").json()
    assert shown["current"]["id"] == "" and [c["id"] for c in shown["choices"]] == ["ol_a", "ol_b"]
    done = client.post("/api/links/overleaf", json={"remote_id": "ol_a"})
    assert done.json()["current"]["locked"] is True
    assert client.post("/api/links/overleaf", json={"remote_id": "ol_b"}).status_code == 409
    assert client.delete("/api/links/overleaf/lock").json()["current"]["locked"] is False
    assert client.get("/api/links/dropbox").status_code == 422

    bind = "/api/notebooklm/bind"
    assert client.post(bind, json={"notebook_id": "made-up"}).status_code == 400
    assert client.post(bind, json={"notebook_id": "nb_1"}).json()["locked"] is True
    assert client.post(bind, json={"notebook_id": "nb_2"}).status_code == 400

    def unreachable(self: NotebookLMBridge, args: list[str], timeout: int = 60) -> str:
        raise NotebookLMError("offline")

    monkeypatch.setattr(NotebookLMBridge, "_run_cli", unreachable)
    assert client.post(bind, json={"notebook_id": "nb_1"}).status_code == 502

    def offline(self: OverleafClient) -> list[dict[str, Any]]:
        raise OverleafCommandError("offline")

    monkeypatch.setattr(OverleafClient, "list_projects", offline)
    assert client.get("/api/links/overleaf").status_code == 502


@pytest.mark.parametrize("answer", ["not json", "{}", '{"notebooks": [1]}'])
def test_an_unreadable_notebook_list_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/notebooklm")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=answer, stderr=""),
    )
    with pytest.raises(NotebookLMError, match="Unexpected answer"):
        NotebookLMBridge(tmp_path).list_notebooks()


def test_sign_ins_show_up_in_the_status(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NOTEBOOKLM_HOME", str(tmp_path / "nlm"))
    auth = AuthManager(config_dir=config_dir, home_dir=tmp_path)
    assert auth.get_status()["notebooklm"] == {"connected": False, "source": "none"}
    stored = tmp_path / "nlm" / "profiles" / "default" / "storage_state.json"
    stored.parent.mkdir(parents=True)
    stored.write_text("{}", encoding="utf-8")
    assert auth.get_status()["notebooklm"]["connected"] is True

    # `lgit login --cookie` is a sign-in too: the Web UI must see it.
    monkeypatch.setattr(OverleafClient, "login_cookie", lambda self, cookie: {})
    assert CliRunner().invoke(cli.app, ["login", "--cookie", "s%3Asecretvalue"]).exit_code == 0
    assert AuthManager(config_dir=config_dir).get_status()["overleaf"]["connected"] is True
