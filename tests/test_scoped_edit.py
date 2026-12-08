"""Tests for v0.9.0 Overleaf AI-Mode: Reverse SyncTeX, Hard-Locked Scoped Edit, MCP & REST API."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit.compiler import LatexCompiler
from leafgit.mcp_server import (
    MCP_TOOL_FUNCTIONS,
    apply_scoped_edit,
    get_scoped_edit_task,
    scoped_edit_prompt,
)
from leafgit.registry import ProjectRegistry
from leafgit.scoped_edit import ScopedEditStore
from leafgit.skills_manager import DEFAULT_SKILLS
from leafgit.synctex_mapper import (
    _align_snippet_in_file,
    _normalize_plain,
    _parse_synctex_output,
    _run_synctex_edit,
    resolve_pdf_selection,
)
from leafgit.web.app import create_app


def _setup_repo(tmp_path: Path, monkeypatch: Any) -> tuple[Path, Path]:
    cfg_dir = tmp_path / "cfg"
    repo_dir = tmp_path / "paper"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "main.tex").write_text(
        "\n".join(
            [
                "\\documentclass{article}",
                "\\begin{document}",
                "\\section{Introduction}",
                "This \\textbf{draft sentence} is very messy and needs polish \\cite{smith2024}.",
                "Keep this untouched line verbatim.",
                "\\end{document}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    reg = ProjectRegistry(config_dir=cfg_dir)
    reg.add_project(name="icml2026", local_path=repo_dir, overleaf_id="ol_scoped")
    reg.set_active("icml2026")
    return cfg_dir, repo_dir


def test_compiler_enables_synctex() -> None:
    comp = LatexCompiler()
    assert "-synctex=1" in comp._build_command("pdflatex", "main.tex")
    assert "-synctex=1" in comp._build_command("latexmk", "main.tex")


def test_synctex_mapper_and_fuzzy_alignment(tmp_path: Path, monkeypatch: Any) -> None:
    _, repo_dir = _setup_repo(tmp_path, monkeypatch)
    tex_file = repo_dir / "main.tex"

    assert _normalize_plain(r"This \textbf{bold} \cite{k} % comment") == "this bold"

    # Parse valid, relative, invalid, and out-of-repo synctex outputs
    valid_out = f"Output:main.pdf\nInput:{tex_file}\nLine:4\n"
    parsed = _parse_synctex_output(valid_out, repo_dir)
    assert parsed == (tex_file.resolve(), 4)
    assert _parse_synctex_output("Input:main.tex\nLine:4\n", repo_dir) == (tex_file.resolve(), 4)
    assert _parse_synctex_output("Input:main.tex\nLine:bad\n", repo_dir) is None
    assert _parse_synctex_output("Input:/etc/passwd\nLine:1\n", repo_dir) is None

    # Empty / unmatched alignment cases
    empty_tex = repo_dir / "empty.tex"
    empty_tex.write_text("", encoding="utf-8")
    assert _align_snippet_in_file(tex_file, "") is None
    assert _align_snippet_in_file(empty_tex, "hello") is None
    assert _align_snippet_in_file(tex_file, "zzzzzzzzzzzzzzzzzzzzzz") is None

    # Exact & fuzzy ratio alignment
    hit = _align_snippet_in_file(tex_file, "draft sentence is very messy", anchor_line=4)
    assert hit is not None and hit[0] == 4 and hit[1] == 4
    fuzzy_hit = _align_snippet_in_file(
        tex_file, "draft sentence is quite messy and requires polish", anchor_line=4
    )
    assert fuzzy_hit is not None and fuzzy_hit[0] == 4

    # _run_synctex_edit missing PDF and missing binary
    assert _run_synctex_edit(repo_dir, repo_dir / "missing.pdf", 1, 10.0, 10.0) is None
    fake_pdf = repo_dir / "main.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4")

    def fake_run_missing(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("synctex")

    monkeypatch.setattr(subprocess, "run", fake_run_missing)
    assert _run_synctex_edit(repo_dir, fake_pdf, 1, 10.0, 10.0) is None

    # Ignored dir skipped during fuzzy fallback + fuzzy match found
    ignored_dir = repo_dir / ".paper_materials"
    ignored_dir.mkdir()
    (ignored_dir / "ignore.tex").write_text("draft sentence is very messy\n", encoding="utf-8")
    res_fuzzy = resolve_pdf_selection(
        repo_dir, "main.tex", 1, 72.0, 72.0, selected_text="draft sentence is very messy"
    )
    assert res_fuzzy.method == "fuzzy"
    assert res_fuzzy.file_path == "main.tex"
    assert res_fuzzy.start_line == 4

    # Anchor fallback when no synctex and no text
    res_anchor = resolve_pdf_selection(repo_dir, "main.tex", 1, 72.0, 72.0, selected_text="")
    assert res_anchor.method == "anchor"
    assert res_anchor.start_line == 1

    # Mock synctex hit -> both text alignment ("synctex") and double-click ("anchor")
    class FakeProc:
        stdout = f"Input:{tex_file}\nLine:4\n"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
    res_sync = resolve_pdf_selection(
        repo_dir, "main.tex", 1, 72.0, 72.0, selected_text="draft sentence is very messy"
    )
    assert res_sync.method == "synctex"
    assert res_sync.start_line == 4

    res_dbl = resolve_pdf_selection(repo_dir, "main.tex", 1, 72.0, 72.0, selected_text="")
    assert res_dbl.method == "anchor"
    assert res_dbl.start_line == 4


def test_scoped_edit_store_hard_lock_and_errors(tmp_path: Path, monkeypatch: Any) -> None:
    _, repo_dir = _setup_repo(tmp_path, monkeypatch)
    store = ScopedEditStore(repo_dir)
    assert store.list_tasks() == []

    # Corrupt JSON recovery
    store.store_path.parent.mkdir(parents=True, exist_ok=True)
    store.store_path.write_text("{corrupt", encoding="utf-8")
    assert store.list_tasks() == []

    # Path escape, missing file, and invalid line range errors
    with pytest.raises(ValueError, match="escapes"):
        store.create_task("icml2026", "../outside.tex", 1, 1, "fix")
    with pytest.raises(FileNotFoundError):
        store.create_task("icml2026", "nope.tex", 1, 1, "fix")
    with pytest.raises(ValueError, match="Invalid line range"):
        store.create_task("icml2026", "main.tex", 1, 99, "fix")

    # Missing edit_id errors
    with pytest.raises(KeyError):
        store.get_task_with_context("missing")
    with pytest.raises(KeyError):
        store.submit_proposal("missing", "x")
    with pytest.raises(KeyError):
        store.accept_task("missing")
    with pytest.raises(KeyError):
        store.reject_task("missing")

    # Create locked task on line 4
    task = store.create_task("icml2026", "main.tex", 4, 4, "Polish sentence")
    assert len(store.list_tasks()) == 1
    ctx = store.get_task_with_context(task.edit_id, context_lines=2)
    assert "\\section{Introduction}" in ctx["readonly_context_before"]
    assert "Keep this untouched line verbatim." in ctx["readonly_context_after"]

    # Cannot accept before proposal
    with pytest.raises(ValueError, match="no proposed replacement"):
        store.accept_task(task.edit_id)

    # Submit proposal and verify hard-locked accept leaves all other lines byte-identical
    proposed = store.submit_proposal(
        task.edit_id,
        r"This \textbf{refined sentence} is concise and rigorous \cite{smith2024}.",
        explanation="Improved clarity",
    )
    assert proposed.status == "ready"
    assert "-This \\textbf{draft sentence}" in proposed.unified_diff
    assert "+This \\textbf{refined sentence}" in proposed.unified_diff

    accepted = store.accept_task(task.edit_id)
    assert accepted.status == "accepted"
    updated_lines = (repo_dir / "main.tex").read_text(encoding="utf-8").splitlines()
    assert updated_lines[2] == "\\section{Introduction}"
    assert "refined sentence" in updated_lines[3]
    assert updated_lines[4] == "Keep this untouched line verbatim."

    # An applied task cannot be applied again
    with pytest.raises(ValueError, match="already accepted"):
        store.accept_task(task.edit_id)

    # Drift protection: the locked lines changed after the proposal
    drift = store.create_task("icml2026", "main.tex", 5, 5, "Will drift")
    store.submit_proposal(drift.edit_id, "Proposed line 5.")
    text = (repo_dir / "main.tex").read_text(encoding="utf-8")
    (repo_dir / "main.tex").write_text(
        text.replace("Keep this untouched line verbatim.", "Edited by hand."), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="changed outside locked span"):
        store.accept_task(drift.edit_id)

    # Auto-apply task + Reject task
    auto_task = store.create_task("icml2026", "main.tex", 5, 5, "Tweak line 5", auto_apply=True)
    done_auto = store.submit_proposal(auto_task.edit_id, "Auto-updated line 5.")
    assert done_auto.status == "accepted"
    assert "Auto-updated line 5." in (repo_dir / "main.tex").read_text(encoding="utf-8")

    rej_task = store.create_task("icml2026", "main.tex", 5, 5, "Will reject")
    rejected = store.reject_task(rej_task.edit_id)
    assert rejected.status == "rejected"


def test_scoped_edit_mcp_and_web_api(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _setup_repo(tmp_path, monkeypatch)
    assert "scoped_inline_edit" in DEFAULT_SKILLS
    assert "get_scoped_edit_task" in MCP_TOOL_FUNCTIONS
    assert "apply_scoped_edit" in MCP_TOOL_FUNCTIONS
    assert "get_scoped_edit_task" in scoped_edit_prompt("edit_123")

    web_app = create_app(config_dir=cfg_dir)
    client = TestClient(web_app)

    # 1. Resolve PDF selection
    r_res = client.post(
        "/api/ide/resolve-selection",
        json={"page": 1, "x_pt": 72.0, "y_pt": 100.0, "selected_text": "draft sentence is very"},
    )
    assert r_res.status_code == 200
    assert r_res.json()["start_line"] == 4

    # 2. Request scoped edit (creates session, mirrors turn, queues outbound prompt)
    req_res = client.post(
        "/api/ide/scoped-edit/request",
        json={
            "file_path": "main.tex",
            "start_line": 4,
            "end_line": 4,
            "instruction": "Polish tone",
            "provider": "claude",
            "session_id": 9999,
        },
    )
    assert req_res.status_code == 200
    edit_id = req_res.json()["task"]["edit_id"]
    sid = req_res.json()["session_id"]

    # Second request reusing existing session_id & invalid range 400 check
    req2 = client.post(
        "/api/ide/scoped-edit/request",
        json={
            "file_path": "main.tex",
            "start_line": 4,
            "end_line": 4,
            "instruction": "Second pass",
            "session_id": sid,
        },
    )
    assert req2.status_code == 200
    bad_req = client.post(
        "/api/ide/scoped-edit/request",
        json={"file_path": "main.tex", "start_line": 1, "end_line": 999, "instruction": "bad"},
    )
    assert bad_req.status_code == 400

    # 3. GET task + 404 check
    assert client.get(f"/api/ide/scoped-edit/{edit_id}").status_code == 200
    assert client.get("/api/ide/scoped-edit/nope").status_code == 404

    # 4. MCP tools get_scoped_edit_task & apply_scoped_edit (via direct call and /api/mcp/call)
    task_ctx = get_scoped_edit_task(edit_id=edit_id)
    assert task_ctx["start_line"] == 4
    mcp_call_res = client.post(
        "/api/mcp/call",
        json={
            "tool": "apply_scoped_edit",
            "arguments": {
                "edit_id": edit_id,
                "replacement_latex": r"This \textbf{polished sentence} is clear \cite{smith2024}.",
                "explanation": "Polished via MCP",
            },
        },
    )
    assert mcp_call_res.status_code == 200
    assert mcp_call_res.json()["result"]["task"]["status"] == "ready"

    # Also test direct apply_scoped_edit & REST /propose + 404
    direct_res = apply_scoped_edit(
        edit_id=edit_id,
        replacement_latex=r"This \textbf{polished sentence} is clear \cite{smith2024}.",
    )
    assert direct_res["task"]["status"] == "ready"
    prop_res = client.post(
        f"/api/ide/scoped-edit/{edit_id}/propose",
        json={"replacement_latex": r"This \textbf{final sentence} is clear \cite{smith2024}."},
    )
    assert prop_res.status_code == 200
    assert (
        client.post(
            "/api/ide/scoped-edit/nope/propose", json={"replacement_latex": "x"}
        ).status_code
        == 404
    )

    # 5. Accept (without recompile and with recompile mocked) + 404 / 409
    acc_res = client.post(f"/api/ide/scoped-edit/{edit_id}/accept", json={"recompile": False})
    assert acc_res.status_code == 200
    assert "final sentence" in (repo_dir / "main.tex").read_text(encoding="utf-8")
    assert (
        client.post(f"/api/ide/scoped-edit/{edit_id}/accept", json={"recompile": False}).status_code
        == 409
    )
    assert (
        client.post("/api/ide/scoped-edit/nope/accept", json={"recompile": False}).status_code
        == 404
    )

    # 6. Reject + 404
    edit2 = req2.json()["task"]["edit_id"]
    assert client.post(f"/api/ide/scoped-edit/{edit2}/reject").status_code == 200
    assert client.post("/api/ide/scoped-edit/nope/reject").status_code == 404

    # 7. Accept with recompile=True (using real pdflatex) + PTY forwarding path
    from leafgit.web.pty_manager import PtyManager

    class _FakePty:
        alive = True
        written: list[str] = []

        def write(self, data: str) -> None:
            self.written.append(data)

    fake_pty = _FakePty()
    orig_init = PtyManager.__init__

    def _patched_init(self: PtyManager) -> None:
        orig_init(self)
        self._sessions["live_claude"] = fake_pty  # type: ignore[assignment]

    monkeypatch.setattr(PtyManager, "__init__", _patched_init)
    pty_app = create_app(config_dir=cfg_dir)
    pty_client = TestClient(pty_app)
    req3 = pty_client.post(
        "/api/ide/scoped-edit/request",
        json={
            "file_path": "main.tex",
            "start_line": 5,
            "end_line": 5,
            "instruction": "Refine L5",
            "pty_session_id": "live_claude",
        },
    )
    assert req3.status_code == 200
    assert req3.json()["forwarded_to_pty"] is True
    assert len(fake_pty.written) == 1
    e3 = req3.json()["task"]["edit_id"]
    pty_client.post(f"/api/ide/scoped-edit/{e3}/propose", json={"replacement_latex": "Refined L5."})
    acc3 = pty_client.post(f"/api/ide/scoped-edit/{e3}/accept", json={"recompile": True})
    assert acc3.status_code == 200
    assert acc3.json()["compile"] is not None

    # Cover empty/comment-only line branch in _align_snippet_in_file
    comment_tex = repo_dir / "comments.tex"
    comment_tex.write_text("% pure comment\n\nReal paragraph text.\n", encoding="utf-8")
    assert _align_snippet_in_file(comment_tex, "Real paragraph text") is not None
