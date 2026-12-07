"""Tests for /leafgit-remote MCP prompt, tools, real-time hook bridge, REST API, and CLI."""

from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit.agent_sessions import AgentSessionStore, load_active_remotes
from leafgit.cli import app as cli_app
from leafgit.mcp_server import (
    MCP_TOOL_FUNCTIONS,
    bind_remote_session,
    leafgit_remote_prompt,
    push_remote_turn,
)
from leafgit.overleaf_wrapper import IGNORED_DIRS, OverleafClient
from leafgit.registry import ProjectRegistry
from leafgit.remote_bridge import (
    extract_remote_url,
    install_remote_command_and_hooks,
    process_remote_sync_event,
)
from leafgit.web.app import create_app

runner = CliRunner()


def _init_project(tmp_path: Path, monkeypatch: Any) -> tuple[Path, Path]:
    cfg_dir = tmp_path / "cfg"
    repo_dir = tmp_path / "paper_repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}Hi\\end{document}\n"
    )
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    reg = ProjectRegistry(config_dir=cfg_dir)
    reg.add_project(name="icml2026", local_path=repo_dir, overleaf_id="ol_test")
    reg.set_active("icml2026")
    return cfg_dir, repo_dir


def test_extract_remote_url_patterns() -> None:
    assert extract_remote_url(None) is None
    assert extract_remote_url("no link here") is None
    assert (
        extract_remote_url("Connect at https://claude.ai/code/session_abc123 now!")
        == "https://claude.ai/code/session_abc123"
    )
    assert (
        extract_remote_url("Open https://antigravity.google/sessions/xyz-9")
        == "https://antigravity.google/sessions/xyz-9"
    )
    assert (
        extract_remote_url("Codex https://chatgpt.com/codex/tasks/42")
        == "https://chatgpt.com/codex/tasks/42"
    )


def test_process_remote_sync_event_full_lifecycle(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _init_project(tmp_path, monkeypatch)
    store = AgentSessionStore(config_dir=cfg_dir)

    # 1. Create new session with auto-extracted Claude Web URL
    first = process_remote_sync_event(
        payload={
            "provider": "claude",
            "native_session_id": "claude-live-001",
            "session_title": "ICML Section 3 Proof",
            "user_message": "Start /remote-control https://claude.ai/code/session_live_001",
            "assistant_message": "Bound to LeafGit and Claude Web.",
            "model_name": "claude-opus-4-6",
        },
        session_store=store,
        repo_path=repo_dir,
        project="icml2026",
    )
    assert first["session_uid"] == "claude-live-001"
    assert first["remote_url"] == "https://claude.ai/code/session_live_001"
    assert first["compacted"] is False

    remotes = load_active_remotes(repo_dir)
    assert remotes["claude"]["url"] == "https://claude.ai/code/session_live_001"

    # 2. Stream a follow-up turn to the same native_session_id
    second = process_remote_sync_event(
        payload={
            "provider": "claude",
            "native_session_id": "claude-live-001",
            "user_message": "Tighten Theorem 1 proof.",
            "assistant_message": "Updated main.tex with concise proof.",
            "remote_url": "https://claude.ai/code/session_live_002",
        },
        session_store=store,
        repo_path=repo_dir,
        project="icml2026",
    )
    assert second["session_id"] == first["session_id"]
    assert second["remote_url"] == "https://claude.ai/code/session_live_002"

    # 3. Trigger PreCompact checkpoint
    compacted = process_remote_sync_event(
        payload={
            "provider": "claude",
            "native_session_id": "claude-live-001",
            "hook_event": "PreCompact",
            "assistant_message": "Compacted checkpoint: Theorem 1 verified.",
        },
        session_store=store,
        repo_path=repo_dir,
        project="icml2026",
    )
    assert compacted["compacted"] is True
    detail = store.get_session_detail(first["session_id"])
    assert detail is not None
    assert "Theorem 1 verified" in detail["session"]["context_summary"]
    assert len(detail["messages"]) == 3


def test_install_remote_command_and_hooks_idempotent_and_corrupt_json(tmp_path: Path) -> None:
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    settings = repo_dir / ".claude" / "settings.local.json"
    settings.parent.mkdir(parents=True)
    settings.write_text("{corrupt json", encoding="utf-8")

    res = install_remote_command_and_hooks(repo_dir, leafgit_url="http://localhost:8765/")
    assert res["command_file"] == ".claude/commands/leafgit-remote.md"
    assert res["hook_script"] == ".paper_materials/agent_sessions/leafgit_hook_sync.py"
    assert res["settings_file"] == ".claude/settings.local.json"
    assert res["leafgit_url"] == "http://localhost:8765"

    assert (repo_dir / res["command_file"]).is_file()
    assert (repo_dir / res["hook_script"]).is_file()
    cfg1 = json.loads(settings.read_text(encoding="utf-8"))
    for ev in ("UserPromptSubmit", "Stop", "PreCompact"):
        assert len(cfg1["hooks"][ev]) == 1

    # Running a second time must be idempotent (no duplicate hook entries)
    install_remote_command_and_hooks(repo_dir, leafgit_url="http://localhost:8765")
    cfg2 = json.loads(settings.read_text(encoding="utf-8"))
    for ev in ("UserPromptSubmit", "Stop", "PreCompact"):
        assert len(cfg2["hooks"][ev]) == 1


def test_generated_hook_script_execution(tmp_path: Path) -> None:
    repo_dir = tmp_path / "hook_repo"
    repo_dir.mkdir()
    received: list[dict[str, Any]] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            received.append(json.loads(body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        res = install_remote_command_and_hooks(repo_dir, leafgit_url=f"http://127.0.0.1:{port}")
        script = repo_dir / res["hook_script"]

        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            "\n".join(
                [
                    "not-json-line",
                    json.dumps(
                        {
                            "type": "assistant",
                            "message": {
                                "role": "assistant",
                                "model": "claude-opus-4-6",
                                "content": [{"type": "text", "text": "Compiled PDF cleanly."}],
                            },
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        env = {**os.environ, "LEAFGIT_AUTH_TOKEN": "tok123"}
        proc = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(
                {
                    "hook_event_name": "Stop",
                    "session_id": "hook-sess-99",
                    "transcript_path": str(transcript),
                }
            ),
            text=True,
            capture_output=True,
            env=env,
            check=True,
        )
        assert proc.returncode == 0
        assert len(received) == 1
        assert received[0]["native_session_id"] == "hook-sess-99"
        assert received[0]["assistant_message"] == "Compiled PDF cleanly."
        assert received[0]["model_name"] == "claude-opus-4-6"
    finally:
        server.shutdown()
        server.server_close()


def test_mcp_prompt_and_remote_tools(tmp_path: Path, monkeypatch: Any) -> None:
    _init_project(tmp_path, monkeypatch)
    assert "bind_remote_session" in MCP_TOOL_FUNCTIONS
    assert "push_remote_turn" in MCP_TOOL_FUNCTIONS

    prompt_text = leafgit_remote_prompt(
        remote_url="https://claude.ai/code/session_mcp_1",
        provider="claude",
        session_title="IEEE Draft",
    )
    assert "bind_remote_session" in prompt_text
    assert "https://claude.ai/code/session_mcp_1" in prompt_text

    bound = bind_remote_session(
        provider="agy",
        session_title="Antigravity Live Draft",
        remote_url="https://antigravity.google/sessions/live-1",
        native_session_id="agy-live-1",
        model_name="gemini-2.5-pro",
    )
    assert bound["project"] == "icml2026"
    assert bound["session_uid"] == "agy-live-1"

    pushed = push_remote_turn(
        session_uid="agy-live-1",
        provider="agy",
        user_message="Refine abstract",
        assistant_message="Abstract tightened to 150 words.",
    )
    assert pushed["session_id"] == bound["session_id"]


def test_web_api_and_cli_remote_sync(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _init_project(tmp_path, monkeypatch)
    web_app = create_app(config_dir=cfg_dir)
    client = TestClient(web_app)

    install_resp = client.post(
        "/api/remote-sync/install",
        json={"leafgit_url": "http://localhost:8765"},
    )
    assert install_resp.status_code == 200
    assert install_resp.json()["command_file"] == ".claude/commands/leafgit-remote.md"

    ev_resp = client.post(
        "/api/remote-sync/event",
        json={
            "provider": "claude",
            "native_session_id": "web-live-77",
            "session_title": "Live WebSocket Sync",
            "user_message": "Run /leafgit-remote https://claude.ai/code/session_ws_77",
            "assistant_message": "Streaming to LeafGit Web UI.",
        },
    )
    assert ev_resp.status_code == 200
    body = ev_resp.json()
    assert body["session_uid"] == "web-live-77"
    assert body["remote_url"] == "https://claude.ai/code/session_ws_77"

    # CLI lgit remote init-hooks
    cli_res = runner.invoke(
        cli_app,
        ["remote", "init-hooks", "--url", "http://127.0.0.1:8765"],
    )
    assert cli_res.exit_code == 0
    assert "Installed /leafgit-remote & hooks" in cli_res.stdout
    assert (repo_dir / ".claude" / "commands" / "leafgit-remote.md").is_file()


def test_overleaf_ignores_claude_dir(tmp_path: Path) -> None:
    assert ".claude" in IGNORED_DIRS
    dest = tmp_path / "dest"
    dest.mkdir()
    zip_file = tmp_path / "fake.zip"
    with zipfile.ZipFile(zip_file, "w") as zf:
        zf.writestr("main.tex", "ok")
        zf.writestr(".claude/commands/leafgit-remote.md", "should not extract")

    def fake_run(args: list[str], cwd: Path | None = None) -> str:
        out_idx = args.index("-o") + 1
        Path(args[out_idx]).write_bytes(zip_file.read_bytes())
        return ""

    client = OverleafClient()
    client._run = fake_run  # type: ignore[method-assign]
    extracted = client.pull("ol_123", dest)
    assert extracted == ["main.tex"]
    assert not (dest / ".claude").exists()


def test_outbound_prompt_queue_and_dispatch_api(tmp_path: Path, monkeypatch: Any) -> None:
    from leafgit.mcp_server import poll_pending_prompts
    from leafgit.remote_bridge import enqueue_outbound_prompt, pop_pending_prompts

    cfg_dir, repo_dir = _init_project(tmp_path, monkeypatch)

    # Empty queue & corrupt JSON handling
    assert pop_pending_prompts(repo_dir) == []
    qfile = repo_dir / ".paper_materials" / "agent_sessions" / "pending_prompts.json"
    qfile.parent.mkdir(parents=True, exist_ok=True)
    qfile.write_text("{bad json", encoding="utf-8")
    assert pop_pending_prompts(repo_dir) == []

    # Corrupt file overwritten cleanly on enqueue
    qfile.write_text("{bad json", encoding="utf-8")
    e1 = enqueue_outbound_prompt(
        repo_dir, provider="claude", prompt="/compact", session_uid="s-1", model_name="claude-opus"
    )
    enqueue_outbound_prompt(repo_dir, provider="codex", prompt="/diff", session_uid="s-2")
    assert e1["prompt"] == "/compact"

    # Pop filtered by provider leaves other provider intact
    claude_only = pop_pending_prompts(repo_dir, provider="claude")
    assert len(claude_only) == 1 and claude_only[0]["prompt"] == "/compact"
    all_left = pop_pending_prompts(repo_dir)
    assert len(all_left) == 1 and all_left[0]["provider"] == "codex"

    # REST dispatch + pending + MCP poll_pending_prompts
    web_app = create_app(config_dir=cfg_dir)
    client = TestClient(web_app)
    d_resp = client.post(
        "/api/remote-sync/dispatch",
        json={"provider": "claude", "session_uid": "s-9", "prompt": "/status"},
    )
    assert d_resp.status_code == 200
    assert d_resp.json()["queued"]["prompt"] == "/status"

    p_resp = client.get("/api/remote-sync/pending", params={"provider": "claude"})
    assert p_resp.status_code == 200
    assert p_resp.json()["count"] == 1

    # Dispatch another and claim via MCP tool poll_pending_prompts
    client.post(
        "/api/remote-sync/dispatch",
        json={"provider": "agy", "session_uid": "a-1", "prompt": "/plan"},
    )
    mcp_res = poll_pending_prompts(provider="agy")
    assert mcp_res["count"] == 1
    assert mcp_res["prompts"][0]["prompt"] == "/plan"
    assert "poll_pending_prompts" in MCP_TOOL_FUNCTIONS
