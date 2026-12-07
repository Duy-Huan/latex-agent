"""100%-coverage tests for LeafGit v1.4.0 Git Worktree Monitor, Stale-TeX Guard & Orca Pool."""

from __future__ import annotations

import py_compile
import subprocess
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit.agent_sessions import AgentSessionStore
from leafgit.cli import app as cli_app
from leafgit.git_ops import GitError, GitManager
from leafgit.mcp_server import (
    MCP_TOOL_FUNCTIONS,
    git_worktrees_status,
    orca_dispatch,
    orca_dispatch_fleet,
    orca_pool_status,
    orca_send_followup,
    orca_sync_and_merge,
)
from leafgit.orca_pool import OrcaPoolClient, OrcaPoolError, export_sidecar_script, route_agent
from leafgit.registry import ProjectRegistry
from leafgit.skills_manager import CORE_MCP_SKILLS
from leafgit.web.app import create_app

runner = CliRunner()


def _init_git_paper_repo(tmp_path: Path, monkeypatch: Any) -> tuple[Path, Path]:
    cfg_dir = tmp_path / "cfg"
    repo_dir = tmp_path / "paper"
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@leafgit.dev"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "LeafGit Test"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    (repo_dir / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nLine 1\n\\end{document}\n",
        encoding="utf-8",
    )
    (repo_dir / "refs.bib").write_text("@article{a, title={A}}\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init paper"], cwd=repo_dir, check=True, capture_output=True
    )

    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    reg = ProjectRegistry(config_dir=cfg_dir)
    reg.add_project(name="icml2026", local_path=repo_dir, overleaf_id="ol_v140")
    reg.set_active("icml2026")
    return cfg_dir, repo_dir


def test_git_worktrees_stale_tex_guard_and_merge(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _init_git_paper_repo(tmp_path, monkeypatch)
    gm = GitManager(repo_dir)

    # Create child worktree 1 (ahead with committed main.tex change)
    wt1 = tmp_path / "wt_codex"
    subprocess.run(
        ["git", "-C", str(repo_dir), "worktree", "add", "-b", "orca/codex-tikz", str(wt1)],
        check=True,
        capture_output=True,
    )
    # Create detached worktree 2 to cover detached branch branch
    wt_det = tmp_path / "wt_detached"
    subprocess.run(
        ["git", "-C", str(repo_dir), "worktree", "add", "--detach", str(wt_det)],
        check=True,
        capture_output=True,
    )

    # Initially synced
    wts0 = gm.list_worktrees()
    assert len(wts0) == 3
    assert gm.file_freshness("main.tex")["is_stale"] is False

    # Dirty edit in child worktree -> freshness == 'dirty' and main.tex is flagged stale!
    (wt1 / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nLine 1\nAgent TikZ Edit\n\\end{document}\n",
        encoding="utf-8",
    )
    fresh_dirty = gm.file_freshness("main.tex")
    assert fresh_dirty["is_stale"] is True
    assert fresh_dirty["warnings"][0]["dirty"] is True  # type: ignore[index]

    # Commit in child worktree -> freshness == 'ahead'
    subprocess.run(["git", "-C", str(wt1), "add", "-A"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(wt1), "commit", "-m", "feat: add TikZ figure"],
        check=True,
        capture_output=True,
    )
    wts_ahead = gm.list_worktrees()
    wt1_info = next(w for w in wts_ahead if w["branch"] == "orca/codex-tikz")
    assert wt1_info["freshness"] == "ahead"
    assert wt1_info["ahead"] == 1
    assert "main.tex" in wt1_info["changed_tex_files"]  # type: ignore[operator]

    # Diff & MCP tool & CLI lgit worktrees
    diff_all = gm.worktree_diff("orca/codex-tikz")
    diff_file = gm.worktree_diff("orca/codex-tikz", file_path="main.tex")
    assert "Agent TikZ Edit" in diff_all
    assert "Agent TikZ Edit" in diff_file
    assert git_worktrees_status()["attention_count"] >= 1
    assert runner.invoke(cli_app, ["worktrees"]).exit_code == 0

    # Create diverged state by committing a different file on main
    (repo_dir / "notes.tex").write_text("% human note\n", encoding="utf-8")
    gm.commit("chore: human note")
    wts_div = gm.list_worktrees()
    wt1_div = next(w for w in wts_div if w["branch"] == "orca/codex-tikz")
    assert wt1_div["freshness"] == "diverged"

    # Web REST endpoints: worktrees, file-freshness, worktree-diff (200 & 400), merge-branch
    client = TestClient(create_app(config_dir=cfg_dir))
    assert client.get("/api/git/worktrees").json()["attention_count"] >= 1
    assert client.get("/api/git/file-freshness", params={"path": "main.tex"}).json()["is_stale"]
    assert (
        client.get("/api/git/worktree-diff", params={"branch": "orca/codex-tikz"}).status_code
        == 200
    )
    assert (
        client.get("/api/git/worktree-diff", params={"branch": "no-such-branch"}).status_code == 400
    )

    # Empty branch error
    with pytest.raises(GitError, match="cannot be empty"):
        gm.merge_branch("   ")
    assert client.post("/api/git/merge-branch", json={"branch": "   "}).status_code == 400

    # Clean merge via REST API clears stale warning!
    m_resp = client.post("/api/git/merge-branch", json={"branch": "orca/codex-tikz"})
    assert m_resp.status_code == 200
    assert gm.file_freshness("main.tex")["is_stale"] is False

    # Merge conflict auto-abort path
    wt_conflict = tmp_path / "wt_conflict"
    subprocess.run(
        ["git", "-C", str(repo_dir), "worktree", "add", "-b", "orca/conflict", str(wt_conflict)],
        check=True,
        capture_output=True,
    )
    (repo_dir / "main.tex").write_text("HUMAN CONFLICT LINE\n", encoding="utf-8")
    gm.commit("human edit")
    (wt_conflict / "main.tex").write_text("AGENT CONFLICT LINE\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(wt_conflict), "add", "-A"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(wt_conflict), "commit", "-m", "agent conflict edit"],
        check=True,
        capture_output=True,
    )
    with pytest.raises(GitError, match="Merge conflict"):
        gm.merge_branch("orca/conflict")


def test_orca_pool_client_routing_sidecar_mcp_web_cli(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _init_git_paper_repo(tmp_path, monkeypatch)
    assert "orca_pool" in CORE_MCP_SKILLS
    assert "orca_dispatch" in MCP_TOOL_FUNCTIONS

    # Export sidecar script and verify it compiles cleanly as valid Python
    sidecar_file = export_sidecar_script(tmp_path / "leafgit_orca_sidecar.py")
    assert sidecar_file.is_file()
    py_compile.compile(str(sidecar_file), doraise=True)

    # Heuristic & @mention routing
    assert route_agent("@claude polish intro") == ("claude", "polish intro")
    assert route_agent("@agy read PDFs") == ("antigravity", "read PDFs")
    assert route_agent("@codex draw TikZ") == ("codex", "draw TikZ")
    assert route_agent("Draw a TikZ architecture diagram") == (
        "codex",
        "Draw a TikZ architecture diagram",
    )
    assert route_agent("Synthesize literature from NotebookLM PDF") == (
        "antigravity",
        "Synthesize literature from NotebookLM PDF",
    )
    assert route_agent("Polish the Introduction prose") == (
        "claude",
        "Polish the Introduction prose",
    )

    client_orca = OrcaPoolClient(repo_dir)
    # Corrupt config recovery + env fallback
    client_orca.sessions_dir.mkdir(parents=True, exist_ok=True)
    client_orca.config_path.write_text("{bad", encoding="utf-8")
    monkeypatch.setenv("LEAFGIT_ORCA_URL", "http://ai-agents:8766")
    monkeypatch.setenv("LEAFGIT_ORCA_TOKEN", "secret-tok")
    assert client_orca._load_config().bridge_url == "http://ai-agents:8766"

    # Unconfigured error when env cleared
    monkeypatch.delenv("LEAFGIT_ORCA_URL", raising=False)
    monkeypatch.delenv("LEAFGIT_ORCA_TOKEN", raising=False)
    client_orca.config_path.unlink()
    assert client_orca.status()["configured"] is False
    with pytest.raises(OrcaPoolError, match="not configured"):
        client_orca.dispatch("hello")
    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        client_orca.dispatch("   ")
    with pytest.raises(ValueError, match="default_worktree"):
        client_orca.configure(default_worktree="bad")

    # Configure external ai-agents sidecar URL
    class _FakeResp:
        def __init__(self, code: int, payload: Any, text: str = "") -> None:
            self.status_code = code
            self._payload = payload
            self.text = text or str(payload)

        def json(self) -> Any:
            return self._payload

    mode = {"behavior": "ok"}

    def fake_get(url: str, **kwargs: Any) -> _FakeResp:
        if mode["behavior"] == "err":
            raise httpx.ConnectError("offline")
        if mode["behavior"] == "http500":
            return _FakeResp(500, {"detail": "boom"}, "boom")
        if url.endswith("/health"):
            return _FakeResp(200, {"online": True, "agents": ["claude", "antigravity", "codex"]})
        return _FakeResp(200, {"ok": True, "data": {"output": "Codex finished TikZ figure."}})

    def fake_post(url: str, **kwargs: Any) -> _FakeResp:
        if mode["behavior"] == "err":
            raise httpx.ConnectError("offline")
        if mode["behavior"] == "http500":
            return _FakeResp(500, {"detail": "boom"}, "boom")
        if url.endswith("/dispatch"):
            return _FakeResp(
                200,
                {
                    "run_id": "run_1",
                    "task_id": "task_1",
                    "dispatch_id": "disp_01",
                    "branch": "orca/codex-tikz",
                    "worktree_path": "/tmp/wt",
                },
            )
        return _FakeResp(200, {"ok": True})

    def fake_delete(url: str, **kwargs: Any) -> _FakeResp:
        if mode["behavior"] == "err":
            raise httpx.ConnectError("offline")
        if mode["behavior"] == "http500":
            return _FakeResp(500, {"detail": "boom"}, "boom")
        return _FakeResp(200, {"ok": True})

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "delete", fake_delete)

    st = client_orca.configure(
        bridge_url="http://ai-agents:8766/",
        auth_token="tok123",
        enabled=True,
        default_worktree="current",
    )
    assert st["online"] is True
    assert st["enabled"] is True

    # Invalid worktree_mode
    with pytest.raises(ValueError, match="worktree_mode"):
        client_orca.dispatch("Edit abstract", worktree_mode="invalid")

    # Successful dispatch, fleet, followup, sync, stop
    store = AgentSessionStore(config_dir=cfg_dir)
    w = client_orca.dispatch(
        "Draw TikZ diagram",
        agent="auto",
        worktree_mode="current",
        model="gpt-5-codex",
        effort="high",
        session_store=store,
        project="icml2026",
    )
    assert w["dispatch_id"] == "disp_01"
    assert w["agent"] == "codex"

    with pytest.raises(ValueError, match="subtasks cannot be empty"):
        client_orca.dispatch_fleet("Goal", [])
    fl = client_orca.dispatch_fleet(
        "Revise paper",
        [{"agent": "claude", "prompt": "Polish intro"}, {"agent": "codex", "prompt": "   "}],
        session_store=store,
        project="icml2026",
    )
    assert fl["count"] == 1

    with pytest.raises(ValueError, match="Follow-up message cannot be empty"):
        client_orca.send_followup("disp_01", "   ")
    assert client_orca.send_followup("disp_01", "Also label axes", interrupt=True)["sent"] is True
    assert client_orca.sync_worker("disp_01", store, "icml2026")["synced"] is True
    assert client_orca.stop_worker("disp_01", release=True)["status"] == "released"

    # Error paths (HTTP 500 & ConnectError)
    for err_mode in ("http500", "err"):
        mode["behavior"] = err_mode
        assert client_orca.status()["online"] is False
        with pytest.raises(OrcaPoolError):
            client_orca.dispatch("Test")
        with pytest.raises(OrcaPoolError):
            client_orca.send_followup("disp_01", "hi")
        with pytest.raises(OrcaPoolError):
            client_orca.sync_worker("disp_01", store, "icml2026")
        with pytest.raises(OrcaPoolError):
            client_orca.stop_worker("disp_01")

    mode["behavior"] = "ok"

    # MCP tools
    assert orca_pool_status()["online"] is True
    assert orca_dispatch("Polish abstract")["worker"]["dispatch_id"] == "disp_01"
    assert orca_dispatch_fleet("Goal", [{"agent": "agy", "prompt": "Check refs"}])["count"] == 1
    assert orca_send_followup("disp_01", "Follow-up")["sent"] is True
    assert orca_sync_and_merge("disp_01", merge=False)["synced"] is True

    # Create a mergeable branch to test orca_sync_and_merge(..., merge=True)
    gm = GitManager(repo_dir)
    gm.commit("save orca config on main")
    gm.create_branch("orca/test-merge", checkout=True)
    (repo_dir / "extra.tex").write_text("% extra\n", encoding="utf-8")
    gm.commit("add extra")
    subprocess.run(
        ["git", "-C", str(repo_dir), "checkout", "main"], check=True, capture_output=True
    )
    merged_res = orca_sync_and_merge("disp_01", merge=True, branch="orca/test-merge")
    assert merged_res["merge"]["merged_branch"] == "orca/test-merge"

    # Web REST API (200 & 400 error paths)
    web = TestClient(create_app(config_dir=cfg_dir))
    assert web.get("/api/orca/status").status_code == 200
    assert web.get("/api/orca/sidecar").json()["filename"] == "leafgit_orca_sidecar.py"
    assert web.post("/api/orca/config", json={"default_worktree": "bad"}).status_code == 400
    assert web.post("/api/orca/config", json={"enabled": True}).status_code == 200
    assert web.post("/api/orca/dispatch", json={"prompt": ""}).status_code == 400
    assert web.post("/api/orca/dispatch", json={"prompt": "@codex plot"}).status_code == 200
    assert web.post("/api/orca/fleet", json={"subtasks": []}).status_code == 400
    assert (
        web.post(
            "/api/orca/fleet",
            json={"objective": "O", "subtasks": [{"agent": "claude", "prompt": "p"}]},
        ).status_code
        == 200
    )
    assert web.post("/api/orca/workers/disp_01/send", json={"message": ""}).status_code == 400
    assert web.post("/api/orca/workers/disp_01/send", json={"message": "ok"}).status_code == 200
    assert web.post("/api/orca/workers/disp_01/sync").status_code == 200
    assert web.delete("/api/orca/workers/disp_01").status_code == 200

    mode["behavior"] = "err"
    assert web.post("/api/orca/workers/disp_01/sync").status_code == 400
    assert web.delete("/api/orca/workers/disp_01").status_code == 400
    mode["behavior"] = "ok"

    # CLI commands: lgit orca status / connect / export-sidecar / dispatch / send
    assert runner.invoke(cli_app, ["orca", "connect", "http://ai-agents:8766"]).exit_code == 0
    assert runner.invoke(cli_app, ["orca", "status"]).exit_code == 0
    assert (
        runner.invoke(
            cli_app, ["orca", "export-sidecar", "--out", str(tmp_path / "cli_sidecar.py")]
        ).exit_code
        == 0
    )
    assert runner.invoke(cli_app, ["orca", "dispatch", "@codex build table"]).exit_code == 0
    assert runner.invoke(cli_app, ["orca", "send", "disp_01", "Looks good"]).exit_code == 0
