"""100% coverage tests for Claude-style Living Context Summary, /compact & Pinned Files."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from leafgit import mcp_server
from leafgit.agent_sessions import AgentSessionStore
from leafgit.web import app as web_app_module


def test_claude_session_context_compaction_and_pins(
    config_dir: Path, sample_git_repo: Path
) -> None:
    store = AgentSessionStore(config_dir=config_dir)
    assert store.get_session_context(9999) is None
    assert store.compact_session(9999) is None
    assert store.update_pins(9999, ["main.tex"]) is None

    # Record a tool action modifying main.tex + a corrupt-JSON tool action
    store.record_tool_action(
        project="paper1",
        agent_source="claude",
        tool_name="write_latex_file",
        arguments={"rel_path": "main.tex"},
        result_summary="ok",
    )
    store.record_tool_action(
        project="paper1",
        agent_source="claude",
        tool_name="compile_project",
        arguments={},
        result_summary="ok",
    )
    with store._connect() as conn:
        conn.execute(
            "UPDATE agent_tool_actions SET arguments_json = '{bad' "
            "WHERE tool_name = 'compile_project'"
        )

    sess = store.log_session(
        project="paper1",
        agent_name="claude",
        model_name="claude-opus-4-6",
        session_title="Single Long Paper Session",
        user_intent="Write full IEEE paper from draft to camera-ready",
        agent_response_summary="Completed Section 1 and Section 2.",
        repo_path=sample_git_repo,
    )
    store.add_message(
        sess.id, "user", "Draft methodology equations " * 40, repo_path=sample_git_repo
    )
    store.add_message(sess.id, "assistant", "Added Eq. (1)-(4) cleanly.", repo_path=sample_git_repo)

    # Pin key context files
    pinned = store.update_pins(
        sess.id,
        ["main.tex", "skills/ieee_conference.md", "main.tex", " "],
        repo_path=sample_git_repo,
    )
    assert pinned is not None
    assert pinned.pinned_files == ["main.tex", "skills/ieee_conference.md"]

    before_ctx = store.get_session_context(sess.id)
    assert before_ctx is not None
    assert "main.tex" in before_ctx["modified_files"]
    assert before_ctx["compaction_count"] == 0
    assert len(before_ctx["active_messages"]) == 2

    # Auto-synthesize compaction summary (no explicit summary passed)
    auto_ctx = store.compact_session(sess.id, repo_path=sample_git_repo)
    assert auto_ctx is not None
    assert auto_ctx["compaction_count"] == 1
    assert "Write full IEEE paper" in auto_ctx["context_summary"]
    assert auto_ctx["active_messages"] == []

    # Explicit compaction with key_decisions & open_tasks
    explicit_ctx = store.compact_session(
        sess.id,
        summary="Methodology & TikZ architecture locked.",
        key_decisions=["Use 8-page IEEE double-blind format", "Keep TikZ in images/"],
        open_tasks=["Run ablation table", "Apply Stanford reviewer matrix"],
        pinned_files=["main.tex", "skills/tikz_diagram.md"],
        repo_path=sample_git_repo,
    )
    assert explicit_ctx is not None
    assert explicit_ctx["compaction_count"] == 2
    assert "Key Decisions:" in explicit_ctx["context_summary"]
    assert explicit_ctx["open_tasks"] == ["Run ablation table", "Apply Stanford reviewer matrix"]

    # Handoff context includes Living Context Summary & Pinned Files
    handoff = store.build_handoff_context(sess.id)
    assert handoff is not None
    assert "## Living Context Summary" in handoff
    assert "skills/tikz_diagram.md" in handoff


def test_session_context_rest_and_mcp_tools(config_dir: Path, sample_git_repo: Path) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={"name": "paper1", "local_path": str(sample_git_repo), "overleaf_id": "ol_1"},
    )

    # MCP empty-session paths
    empty_ctx = mcp_server.get_session_context(project="paper1")
    assert empty_ctx["session"] is None
    with pytest.raises(ValueError, match="No session found to compact"):
        mcp_server.compact_session_context(summary="x", project="paper1")
    with pytest.raises(ValueError, match="No session found to pin"):
        mcp_server.update_session_pins(pinned_files=["main.tex"], project="paper1")

    # Create session via REST
    s = client.post(
        "/api/agent/sessions",
        json={
            "agent_name": "claude",
            "model_name": "claude-opus-4-6",
            "session_title": "Continuous Paper Session",
            "user_intent": "Edit paper end-to-end",
            "agent_response_summary": "Ready.",
        },
    ).json()
    sid = s["id"]
    uid = s["session_uid"]

    # REST /pins, /compact, /context + 404 checks
    assert (
        client.put(
            f"/api/agent/sessions/{sid}/pins", json={"pinned_files": ["main.tex"]}
        ).status_code
        == 200
    )
    assert (
        client.put("/api/agent/sessions/99999/pins", json={"pinned_files": []}).status_code == 404
    )

    comp = client.post(
        f"/api/agent/sessions/{sid}/compact",
        json={"summary": "Sec 1-3 complete.", "open_tasks": ["Polish abstract"]},
    )
    assert comp.status_code == 200
    assert comp.json()["compaction_count"] == 1
    assert client.post("/api/agent/sessions/99999/compact", json={}).status_code == 404

    ctx_res = client.get(f"/api/agent/sessions/{sid}/context")
    assert ctx_res.status_code == 200
    assert ctx_res.json()["context_summary"] == "Sec 1-3 complete."
    assert client.get("/api/agent/sessions/99999/context").status_code == 404

    # MCP tools: get_session_context, update_session_pins, compact_session_context
    pin_mcp = mcp_server.update_session_pins(
        ["main.tex", "refs.bib"], session_uid=uid, project="paper1"
    )
    assert pin_mcp["session"]["pinned_files"] == ["main.tex", "refs.bib"]
    comp_mcp = mcp_server.compact_session_context(
        summary="Ready for camera-ready build.",
        session_uid=uid,
        key_decisions=["Keep 8 pages"],
        project="paper1",
    )
    assert comp_mcp["compaction_count"] == 2
    ctx_mcp = mcp_server.get_session_context(session_uid=uid, project="paper1")
    assert "Ready for camera-ready build." in ctx_mcp["context_summary"]
