"""100% coverage tests for LeafGit v0.5.0 Multi-Device Remote-Control-First workflow."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import mcp_server
from leafgit.agent_sessions import (
    AgentSessionStore,
    get_device_id,
    load_active_remotes,
    save_active_remote,
)
from leafgit.cli import app as cli_app
from leafgit.registry import ProjectRegistry
from leafgit.web import app as web_app_module
from leafgit.web.pty_manager import PtyManager

runner = CliRunner()


def test_multi_device_zero_conflict_sync_hydration_and_handoff(
    tmp_path: Path, sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEAFGIT_DEVICE_NAME", "home-pc")
    assert get_device_id() == "home-pc"

    # Two independent SQLite stores simulating Home PC and Remote Laptop
    pc_store = AgentSessionStore(config_dir=tmp_path / "pc_cfg")
    laptop_store = AgentSessionStore(config_dir=tmp_path / "laptop_cfg")

    # Empty repo hydration & missing export/handoff
    assert laptop_store.hydrate_from_repo(sample_git_repo, "paper1") == {
        "imported": 0,
        "updated": 0,
    }
    assert pc_store.export_session_record(9999, sample_git_repo) is None
    assert pc_store.build_handoff_context(9999) is None

    # Home PC creates a session with remote_url + multimodal message
    s_pc = pc_store.log_session(
        project="paper1",
        agent_name="claude",
        model_name="claude-opus-4-6",
        session_title="Home PC Methodology Draft",
        user_intent="Write Section 3 proofs",
        agent_response_summary="Added Theorem 1 and verified pdflatex.",
        commit_sha="abc1234",
        remote_url="https://claude.ai/code/home_pc_live",
        repo_path=sample_git_repo,
    )
    pc_store.add_message(
        s_pc.id,
        "user",
        "Check attached ablation plot",
        attachments=[{"rel_path": ".paper_materials/chat_attachments/plot.png", "is_image": True}],
        repo_path=sample_git_repo,
    )

    # Laptop creates a separate offline session on the SAME repo -> zero conflict!
    s_lap = laptop_store.log_session(
        project="paper1",
        agent_name="agy",
        model_name="antigravity-pro",
        session_title="Laptop Offline Related Work",
        user_intent="Draft Section 2 on flight",
        agent_response_summary="Drafted 3 paragraphs.",
        repo_path=sample_git_repo,
        device_id="laptop",
    )
    assert s_lap.device_id == "laptop"

    # Drop a corrupt JSON file and non-dict session file to verify resilience
    rec_dir = sample_git_repo / ".paper_materials" / "agent_sessions" / "records"
    (rec_dir / "bad.json").write_text("{corrupt", encoding="utf-8")
    (rec_dir / "nodict.json").write_text(json.dumps({"session": "invalid"}), encoding="utf-8")

    # Laptop hydrates Home PC's session + messages + remote_url
    stats1 = laptop_store.hydrate_from_repo(sample_git_repo, "paper1")
    assert stats1["imported"] == 1
    assert stats1["updated"] == 1
    # Re-hydrating is idempotent (updates without duplicating messages)
    stats2 = laptop_store.hydrate_from_repo(sample_git_repo, "paper1")
    assert stats2["imported"] == 0
    assert stats2["updated"] == 2

    all_lap = laptop_store.list_sessions(project="paper1")
    assert len(all_lap) == 2
    pc_on_lap = next(s for s in all_lap if s.session_uid == s_pc.session_uid)
    assert pc_on_lap.device_id == "home-pc"
    detail = laptop_store.get_session_detail(pc_on_lap.id)
    assert detail is not None
    assert len(detail["messages"]) == 1

    # Cross-device Handoff Context includes device, commit, remote URL & attachments
    handoff = laptop_store.build_handoff_context(pc_on_lap.id)
    assert handoff is not None
    assert "home-pc" in handoff
    assert "https://claude.ai/code/home_pc_live" in handoff
    assert "@.paper_materials/chat_attachments/plot.png" in handoff

    # Active remotes storage & corrupt fallback
    remotes = load_active_remotes(sample_git_repo)
    assert remotes["claude"]["url"] == "https://claude.ai/code/home_pc_live"
    active_file = sample_git_repo / ".paper_materials" / "agent_sessions" / "active_remotes.json"
    active_file.write_text("{broken", encoding="utf-8")
    assert load_active_remotes(sample_git_repo) == {}
    save_active_remote(sample_git_repo, "agy", "https://antigravity.google/live", device_id="pc")
    assert load_active_remotes(sample_git_repo)["agy"]["device_id"] == "pc"


def test_pty_backend_auto_captures_remote_control_url(sample_git_repo: Path) -> None:
    mgr = PtyManager()
    sess = mgr.get_or_create("rc_test", "sh", sample_git_repo)
    sess.write("echo https://claude.ai/code/auto_captured_999\n")
    for _ in range(20):
        sess.read_chunk(timeout=0.05)
        if getattr(sess, "remote_url", None):
            break
    assert sess.to_dict()["remote_url"] == "https://claude.ai/code/auto_captured_999"
    sess.terminate()


def test_multi_device_rest_and_mcp_handoff(config_dir: Path, sample_git_repo: Path) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={"name": "paper1", "local_path": str(sample_git_repo), "overleaf_id": "ol_1"},
    )

    # MCP get_session_handoff when empty
    empty_h = mcp_server.get_session_handoff(project="paper1")
    assert "No prior sessions" in empty_h["handoff_context"]

    # Create session & publish active remote via REST
    s = client.post(
        "/api/agent/sessions",
        json={
            "agent_name": "claude",
            "model_name": "claude-opus-4-6",
            "session_title": "Remote Control Test",
            "user_intent": "Test remote hub",
            "agent_response_summary": "Live.",
            "remote_url": "https://claude.ai/code/rest_1",
        },
    ).json()

    pub_res = client.post(
        "/api/agent/remotes/publish",
        json={"provider": "agy", "url": "https://antigravity.google/rest_2"},
    )
    assert pub_res.status_code == 201
    assert client.post("/api/agent/remotes/publish", json={"provider": "agy"}).status_code == 400

    rem_res = client.get("/api/agent/remotes")
    assert rem_res.status_code == 200
    assert "claude" in rem_res.json()["remotes"]
    assert "agy" in rem_res.json()["remotes"]

    # Hydrate & Handoff REST endpoints
    assert client.post("/api/agent/sessions/hydrate").status_code == 200
    hf = client.get(f"/api/agent/sessions/{s['id']}/handoff")
    assert hf.status_code == 200
    assert "Remote Control Test" in hf.json()["handoff_context"]
    assert client.get("/api/agent/sessions/99999/handoff").status_code == 404

    # MCP get_session_handoff (latest & by session_uid)
    mcp_latest = mcp_server.get_session_handoff(project="paper1")
    assert mcp_latest["session_uid"] == s["session_uid"]
    mcp_uid = mcp_server.get_session_handoff(session_uid=s["session_uid"], project="paper1")
    assert "Remote Control Test" in mcp_uid["handoff_context"]


def test_cli_config_remote_bootstrap_and_lfs(
    config_dir: Path, sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(config_dir))
    reg = ProjectRegistry(config_dir=config_dir)
    reg.add_project(name="paper1", local_path=sample_git_repo, overleaf_id="ol_1")

    # lgit config
    assert runner.invoke(cli_app, ["config"]).exit_code == 0
    res_cfg = runner.invoke(cli_app, ["config", "--device", "home-pc", "--role", "primary"])
    assert res_cfg.exit_code == 0
    assert "home-pc" in res_cfg.stdout
    assert runner.invoke(cli_app, ["config", "--role", "invalid"]).exit_code == 1

    # lgit remote list (empty), publish, list, open
    assert "No active" in runner.invoke(cli_app, ["remote", "list"]).stdout
    assert runner.invoke(cli_app, ["remote", "open", "claude"]).exit_code == 1
    pub = runner.invoke(
        cli_app,
        ["remote", "publish", "claude", "https://claude.ai/code/cli_live", "-m", "claude-opus-4-6"],
    )
    assert pub.exit_code == 0
    assert "https://claude.ai/code/cli_live" in runner.invoke(cli_app, ["remote", "list"]).stdout
    assert "cli_live" in runner.invoke(cli_app, ["remote", "open", "claude"]).stdout

    # lgit repo init-lfs (first run adds rules for .paper_materials/ and others/; second is no-op)
    lfs1 = runner.invoke(cli_app, ["repo", "init-lfs"])
    assert lfs1.exit_code == 0
    assert "17 added" in lfs1.stdout
    attrs_text = (sample_git_repo / ".gitattributes").read_text(encoding="utf-8")
    assert ".paper_materials/**/*.pdf filter=lfs" in attrs_text
    assert "others/**/*.bin filter=lfs" in attrs_text
    assert "others/**/*.parquet filter=lfs" in attrs_text
    assert "others/**/*.zip filter=lfs" in attrs_text
    lfs2 = runner.invoke(cli_app, ["repo", "init-lfs"])
    assert "0 added" in lfs2.stdout

    # Set up a bare remote matching sample_git_repo's branch
    cur_branch = subprocess.run(
        ["git", "-C", str(sample_git_repo), "rev-parse", "--abbrev-ref", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    bare = tmp_path / "origin.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", cur_branch, str(bare)], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(sample_git_repo), "remote", "add", "origin", str(bare)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sample_git_repo), "push", "-u", "origin", "HEAD"],
        check=True,
        capture_output=True,
    )

    # Publish with --push and open with --pull
    pub_push = runner.invoke(
        cli_app, ["remote", "publish", "agy", "https://antigravity.google/pushed", "--push"]
    )
    assert pub_push.exit_code == 0
    open_pull = runner.invoke(cli_app, ["remote", "open", "agy", "--pull"])
    assert open_pull.exit_code == 0
    assert "antigravity.google/pushed" in open_pull.stdout

    # lgit bootstrap on a fresh Laptop config dir
    laptop_cfg = tmp_path / "laptop_boot_cfg"
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(laptop_cfg))
    clone_dest = tmp_path / "laptop_paper"
    boot = runner.invoke(
        cli_app, ["bootstrap", str(bare), "--dir", str(clone_dest), "--name", "paper_lap"]
    )
    assert boot.exit_code == 0
    assert "Bootstrapped 'paper_lap'" in boot.stdout
    assert (clone_dest / ".paper_materials" / "agent_sessions" / "active_remotes.json").exists()
