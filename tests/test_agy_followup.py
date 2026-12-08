"""Regression tests for bugs 2-8 and NotebookLM timeouts from E2E verification."""

from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from leafgit import skills_manager
from leafgit.auth_manager import AuthManager
from leafgit.compiler import CompileResult
from leafgit.notebooklm_bridge import (
    _ASK_TIMEOUT,
    _SOURCE_ADD_TIMEOUT,
    NotebookLMBridge,
    _extract_added_source_id,
    _format_citation,
    _is_empty_source_list,
)
from leafgit.orchestra import PaperOrchestra
from leafgit.skills_manager import create_and_compile_tikz_figure
from leafgit.web import app as web_app_module


def _recv_text(ws: Any, timeout: float = 5.0) -> str:
    result: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=1)

    def _worker() -> None:
        try:
            result.put(("ok", ws.receive_text()))
        except BaseException as exc:
            result.put(("err", exc))

    threading.Thread(target=_worker, daemon=True).start()
    try:
        kind, payload = result.get(timeout=timeout)
    except queue.Empty as exc:
        raise TimeoutError(f"ws.receive_text() timed out after {timeout}s") from exc
    if kind == "err":
        raise payload
    return str(payload)


def test_ws_pty_drains_output_and_closes_cleanly_on_fast_exit(
    config_dir: Path, sample_git_repo: Path
) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_1",
        },
    )

    with client.websocket_connect("/ws/pty?cmd=sh&session_id=eof_sh&persist=false") as ws:
        ws.send_text("printf 'FAST_EOF_\\303'; exit\n")
        collected = ""
        disconnected = False
        for _ in range(30):
            try:
                collected += _recv_text(ws, timeout=5.0)
            except WebSocketDisconnect:
                disconnected = True
                break
        assert disconnected is True
        assert "FAST_EOF_" in collected
        assert "\ufffd" in collected


def test_auth_manager_explicit_git_credentials_path_and_env_isolation(
    tmp_path: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "LEAFGIT_GIT_CREDENTIALS" not in os.environ

    env_creds = tmp_path / "env_creds"
    explicit_creds = tmp_path / "explicit_creds"
    env_creds.write_text("https://env_u:tok_env@github.com\n", encoding="utf-8")
    explicit_creds.write_text(
        "https://exp_u:tok_exp@github.com\nhttps://keep:tok@gitlab.com\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LEAFGIT_GIT_CREDENTIALS", str(env_creds))

    mgr = AuthManager(
        config_dir=config_dir,
        home_dir=tmp_path / "home",
        git_credentials_path=explicit_creds,
    )
    (tmp_path / "home").mkdir()
    mgr.clear_github_auth()
    assert explicit_creds.read_text(encoding="utf-8") == "https://keep:tok@gitlab.com\n"
    assert env_creds.read_text(encoding="utf-8") == "https://env_u:tok_env@github.com\n"


def test_notebooklm_yes_flag_dedup_citations_prune_and_timeouts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "paper"
    repo.mkdir()
    exp_dir = repo / ".paper_materials" / "02_experimental_logs"
    exp_dir.mkdir(parents=True)
    (exp_dir / "sample_exp.md").write_text("F1 is 0.89.\n", encoding="utf-8")
    (exp_dir / "legacy.md").write_text("Legacy note.\n", encoding="utf-8")

    bridge = NotebookLMBridge(repo)
    bridge.bind_notebook("nb-real-087", title="leafgit-test")
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/local/bin/notebooklm")

    # Helper unit checks
    assert _is_empty_source_list("[]") is True
    assert _is_empty_source_list("{}") is True
    assert _is_empty_source_list(json.dumps({"sources": [], "count": 0})) is True
    assert _is_empty_source_list("not-json") is False
    assert _extract_added_source_id(json.dumps({"source": {"id": "id-nested"}})) == "id-nested"
    assert _extract_added_source_id(json.dumps({"source_id": "id-flat"})) == "id-flat"
    assert _extract_added_source_id("[]") == ""
    assert _extract_added_source_id("ok") == ""
    assert _format_citation({"source_id": "s1"}, {"s1": "Paper.pdf"}) == "Paper.pdf"
    assert _format_citation({"unknown": 1}, {}) == "{'unknown': 1}"

    seen_calls: list[tuple[list[str], int | None]] = []
    remote_sources: list[dict[str, Any]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen_calls.append((cmd, kwargs.get("timeout")))
        if cmd[1:3] == ["source", "add"]:
            src = cmd[3]
            if src.endswith("sample_exp.md"):
                remote_sources.append(
                    {"id": "rid-exp", "title": "sample_exp.md", "url": None, "type": "markdown"}
                )
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"source": {"id": "rid-exp"}}), stderr=""
                )
            # Simulate a legacy/non-JSON add response for legacy.md
            remote_sources.append(
                {"id": "rid-leg", "title": "legacy.md", "url": None, "type": "markdown"}
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="added", stderr="")
        if cmd[1:3] == ["source", "list"]:
            payload = {
                "notebook_id": "nb-real-087",
                "sources": list(remote_sources),
                "count": len(remote_sources),
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
        if cmd[1:3] == ["source", "delete"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="deleted", stderr="")
        if cmd[1] == "ask":
            payload = {
                "answer": "F1 is 0.89 [1].",
                "references": [
                    {
                        "source_id": "rid-exp",
                        "citation_number": 1,
                        "cited_text": "F1 is 0.89.",
                    }
                ],
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    # 1. Push materials -> longer timeout + --json captures remote_id for sample_exp.md
    push_res = bridge.sync_sources(direction="push", sync_bib_urls=False, sync_materials=True)
    assert len(push_res["added"]) == 2
    add_calls = [(c, t) for c, t in seen_calls if c[1:3] == ["source", "add"]]
    assert all("--json" in c and t == _SOURCE_ADD_TIMEOUT for c, t in add_calls)

    # 2. Pull sync -> does NOT duplicate either sample_exp.md (matched by remote_id)
    #    or legacy.md (backfilled by title), leaving total_synced == 2
    pull_res = bridge.sync_sources(direction="pull")
    assert pull_res["pulled"] == []
    assert pull_res["total_synced"] == 2
    by_title = {s["title"]: s for s in bridge.status()["synced_sources"]}
    assert by_title["sample_exp.md"]["remote_id"] == "rid-exp"
    assert by_title["legacy.md"]["remote_id"] == "rid-leg"

    # 3. Query -> longer timeout + clean human-readable citation "[1] sample_exp.md"
    q_res = bridge.query("What is F1?")
    assert q_res.citations == ["[1] sample_exp.md"]
    ask_calls = [(c, t) for c, t in seen_calls if c[1] == "ask"]
    assert ask_calls[-1][1] == _ASK_TIMEOUT

    # 4. Delete source -> passes --yes to notebooklm source delete
    del_res = bridge.delete_source("rid-exp", delete_remote=True)
    assert del_res["remote_deleted"] is True
    del_calls = [c for c, _ in seen_calls if c[1:3] == ["source", "delete"]]
    assert "--yes" in del_calls[-1]

    # 5. Remote becomes completely empty ({"sources": []}) -> pull prunes remaining local entry
    remote_sources.clear()
    prune_res = bridge.sync_sources(direction="pull")
    assert prune_res["removed_remote"] == ["legacy.md"]
    assert prune_res["total_synced"] == 0


def test_tikz_no_double_wrap_full_doc_and_failed_compile_omits_snippet(
    sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_compile(project_dir: Path, main_tex: str, engine: str = "pdflatex") -> CompileResult:
        ok = "fail" not in main_tex
        return CompileResult(
            success=ok,
            engine=engine,
            pdf_path=str(project_dir / Path(main_tex).with_suffix(".pdf")) if ok else None,
            duration_ms=10,
        )

    fake_comp = MagicMock()
    fake_comp.compile.side_effect = fake_compile
    monkeypatch.setattr(skills_manager, "LatexCompiler", lambda: fake_comp)

    # Wrapped tikzpicture input is NOT double-wrapped
    res1 = create_and_compile_tikz_figure(
        sample_git_repo,
        "wrapped_fig",
        r"\begin{tikzpicture}\node[draw]{A};\end{tikzpicture}",
    )
    assert res1["success"] is True
    tex1 = (sample_git_repo / "images" / "wrapped_fig.tex").read_text(encoding="utf-8")
    assert tex1.count(r"\begin{tikzpicture}") == 1

    # Full standalone document input is written verbatim
    full_doc = (
        r"\documentclass[tikz]{standalone}"
        r"\begin{document}\begin{tikzpicture}\node{B};\end{tikzpicture}\end{document}"
    )
    res2 = create_and_compile_tikz_figure(sample_git_repo, "full_doc_fig", full_doc)
    assert res2["success"] is True
    tex2 = (sample_git_repo / "images" / "full_doc_fig.tex").read_text(encoding="utf-8")
    assert tex2.count(r"\documentclass") == 1

    # Failed compilation returns empty latex_snippet and pdf_path=None
    res_fail = create_and_compile_tikz_figure(sample_git_repo, "fail_fig", r"\badcmd")
    assert res_fail["success"] is False
    assert res_fail["pdf_path"] is None
    assert res_fail["latex_snippet"] == ""


def test_orchestra_invalid_verdict_error_lists_allowed_values(sample_git_repo: Path) -> None:
    with pytest.raises(ValueError, match="improvement, neutral, degradation"):
        PaperOrchestra(sample_git_repo).record_review("accept", "looks good")
