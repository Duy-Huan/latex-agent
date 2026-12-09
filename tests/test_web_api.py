"""TDD tests for leafgit.web.app (FastAPI REST + WebSocket)."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from leafgit.compiler import CompileResult
from leafgit.overleaf_wrapper import OverleafAuthError
from leafgit.web import app as web_app_module


def test_index_serves_html(config_dir: Path) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert "LeafGit" in res.text


def test_projects_crud_and_file_operations(config_dir: Path, sample_git_repo: Path) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)

    # Empty initially
    assert client.get("/api/projects").json()["projects"] == []
    assert client.get("/api/files").status_code == 404

    # Add project
    res_add = client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
            "main_tex": "main.tex",
            "engine": "pdflatex",
        },
    )
    assert res_add.status_code == 201
    assert res_add.json()["name"] == "paper1"

    # Duplicate returns 409
    res_dup = client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
        },
    )
    assert res_dup.status_code == 409

    # Activate existing & missing
    assert client.post("/api/projects/paper1/activate").status_code == 200
    assert client.post("/api/projects/missing/activate").status_code == 404

    # List files
    files_res = client.get("/api/files")
    assert files_res.status_code == 200
    paths = [f["path"] for f in files_res.json()["files"]]
    assert "main.tex" in paths
    assert "refs.bib" in paths

    # Read file
    read_res = client.get("/api/files/content", params={"path": "main.tex"})
    assert read_res.status_code == 200
    assert "Hello LeafGit!" in read_res.json()["content"]

    # Missing file -> 404, path traversal -> 400
    assert client.get("/api/files/content", params={"path": "nope.tex"}).status_code == 404
    assert client.get("/api/files/content", params={"path": "../secret.txt"}).status_code == 400

    # Save file
    save_res = client.put(
        "/api/files/content",
        json={
            "path": "main.tex",
            "content": "\\documentclass{article}\\begin{document}Saved\\end{document}\n",
        },
    )
    assert save_res.status_code == 200
    assert "Saved" in (sample_git_repo / "main.tex").read_text(encoding="utf-8")

    # Save traversal -> 400
    assert (
        client.put("/api/files/content", json={"path": "../bad.tex", "content": "x"}).status_code
        == 400
    )

    # Delete project & missing
    assert client.delete("/api/projects/paper1").status_code == 200
    assert client.delete("/api/projects/paper1").status_code == 404


def test_compile_pdf_git_overleaf_and_websocket(
    config_dir: Path, sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)

    client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
        },
    )

    # PDF missing before compile
    assert client.get("/api/pdf").status_code == 404

    # Mock compiler
    pdf_file = sample_git_repo / "main.pdf"

    def fake_compile(*args: object, **kwargs: object) -> CompileResult:
        pdf_file.write_bytes(b"%PDF-1.4\n%test\n")
        return CompileResult(
            success=True,
            pdf_path=str(pdf_file),
            engine="pdflatex",
            duration_ms=33,
            errors=[],
            warnings=[],
            raw_log_excerpt="ok",
        )

    fake_comp = MagicMock()
    fake_comp.compile.side_effect = fake_compile
    monkeypatch.setattr(web_app_module, "LatexCompiler", lambda: fake_comp)

    comp_res = client.post("/api/compile", json={})
    assert comp_res.status_code == 200
    assert comp_res.json()["success"] is True

    pdf_res = client.get("/api/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"

    # Git status & commit
    (sample_git_repo / "main.tex").write_text("web edit\n", encoding="utf-8")
    git_st = client.get("/api/git/status")
    assert git_st.status_code == 200
    assert git_st.json()["status"]["clean"] is False
    assert "+web edit" in git_st.json()["diff"]

    commit_res = client.post("/api/git/commit", json={"message": "Web commit", "push": False})
    assert commit_res.status_code == 200
    assert commit_res.json()["commit"] is not None

    fake_gm = MagicMock()
    fake_gm.commit.return_value = "abc1234"
    fake_gm.publish.return_value = {"branch": "main", "pushed": 1}
    fake_gm.auto_backup.return_value = None
    monkeypatch.setattr(web_app_module, "GitManager", lambda _p: fake_gm)
    commit_push_res = client.post("/api/git/commit", json={"message": "Web push", "push": True})
    assert commit_push_res.status_code == 200
    assert commit_push_res.json()["pushed"] is True
    fake_gm.publish.assert_called_once()

    # Mock Overleaf client
    fake_ol = MagicMock()
    fake_ol.pull.return_value = ["main.tex"]
    fake_ol.push.return_value = ["main.tex"]
    fake_ol.login_cookie.return_value = {"ok": True}
    monkeypatch.setattr(web_app_module, "OverleafClient", lambda: fake_ol)

    assert client.post("/api/overleaf/pull", json={"auto_backup": True}).status_code == 200
    assert client.post("/api/overleaf/push").status_code == 200
    assert (
        client.post("/api/overleaf/login", json={"cookie": "overleaf_session2=ok"}).status_code
        == 200
    )

    # Auth error returns 401
    fake_ol.pull.side_effect = OverleafAuthError("session expired")
    assert client.post("/api/overleaf/pull", json={"auto_backup": False}).status_code == 401

    # Events endpoint & WebSocket real-time stream
    events_res = client.get("/api/events")
    assert events_res.status_code == 200
    assert len(events_res.json()["events"]) >= 1

    # A push reads Overleaf first, so an expired session stops it before anything is sent.
    assert client.post("/api/overleaf/push").status_code == 401
    fake_ol.pull.side_effect = None

    with client.websocket_connect("/ws/events") as ws:
        assert client.post("/api/overleaf/push").status_code == 200
        msg = ws.receive_json()
        assert msg["event_type"] == "overleaf_push"

    # Worktree parity endpoint
    from leafgit.overleaf_wrapper import WorktreeParity

    fake_ol.check_parity.return_value = WorktreeParity(
        in_sync=True, matched=["main.tex"], only_local=[], only_remote=[]
    )
    parity_res = client.get("/api/overleaf/parity")
    assert parity_res.status_code == 200
    assert parity_res.json()["in_sync"] is True

    fake_ol.check_parity.side_effect = OverleafAuthError("expired")
    assert client.get("/api/overleaf/parity").status_code == 401

    # MCP Server UI API endpoints
    tools_res = client.get("/api/mcp/tools")
    assert tools_res.status_code == 200
    body = tools_res.json()
    assert body["server_name"] == "leafgit"
    assert len(body["tools"]) >= 10
    assert "lgit" in body["configs"]["local"]

    monkeypatch.delenv("LEAFGIT_CONFIG_DIR", raising=False)
    call_res = client.post("/api/mcp/call", json={"tool": "list_projects", "arguments": {}})
    assert call_res.status_code == 200
    assert call_res.json()["result"]["active_project"] == "paper1"

    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(config_dir))
    call_res2 = client.post("/api/mcp/call", json={"tool": "list_projects", "arguments": {}})
    assert call_res2.status_code == 200

    assert (
        client.post("/api/mcp/call", json={"tool": "unknown_tool", "arguments": {}}).status_code
        == 404
    )
    assert (
        client.post(
            "/api/mcp/call", json={"tool": "read_latex_file", "arguments": {"bad_arg": 1}}
        ).status_code
        == 400
    )

    # GitTree endpoint
    fake_gm.graph.return_value = [
        {
            "graph": "* ",
            "sha": "abc1234",
            "parents": [],
            "refs": "HEAD -> main",
            "author": "Researcher",
            "date": "2026-12-06",
            "message": "Initial paper commit",
        }
    ]
    fake_gm.branches_and_tags.return_value = {
        "current_branch": "main",
        "branches": ["main"],
        "tags": ["v0.1.0"],
    }
    fake_gm.worktree_tree.return_value = [{"path": "main.tex", "status": "clean"}]
    tree_res = client.get("/api/git/tree")
    assert tree_res.status_code == 200
    tree_body = tree_res.json()
    assert tree_body["current_branch"] == "main"
    assert len(tree_body["graph"]) == 1
    assert tree_body["worktree_tree"][0]["path"] == "main.tex"

    # 3-way sync dry-run, sync, and auth error
    fake_ol.list_files.return_value = [{"id": "d1", "path": "main.tex"}]
    fake_ol.pull.side_effect = None
    fake_ol.pull.return_value = ["main.tex", "refs.bib"]
    fake_ol.push.return_value = ["main.tex"]

    dry_res = client.post("/api/sync/3way", json={"dry_run": True, "push_github": False})
    assert dry_res.status_code == 200
    assert dry_res.json()["dry_run"] is True

    sync_res = client.post("/api/sync/3way", json={"dry_run": False, "push_github": False})
    assert sync_res.status_code == 200
    assert sync_res.json()["status"] == "synced"

    fake_ol.list_files.side_effect = OverleafAuthError("expired")
    assert client.post("/api/sync/3way", json={"dry_run": True}).status_code == 401
    fake_ol.list_files.side_effect = None

    # Daemon status, start, stop
    assert client.get("/api/daemon/status").json()["running"] is False
    start_res = client.post(
        "/api/daemon/start", json={"interval_seconds": 60, "push_github": False}
    )
    assert start_res.status_code == 200
    assert start_res.json()["running"] is True
    stop_res = client.post("/api/daemon/stop")
    assert stop_res.status_code == 200
    assert stop_res.json()["running"] is False


def test_auth_token_middleware_protects_api(config_dir: Path) -> None:
    secured_app = web_app_module.create_app(config_dir=config_dir, auth_token="secret-tok")
    client = TestClient(secured_app)

    # Index HTML stays accessible, /api/* requires token
    assert client.get("/").status_code == 200
    assert client.get("/api/projects").status_code == 401
    assert (
        client.get("/api/projects", headers={"Authorization": "Bearer secret-tok"}).status_code
        == 200
    )
    assert client.get("/api/projects", headers={"X-LeafGit-Token": "secret-tok"}).status_code == 200
    assert client.get("/api/projects", params={"token": "secret-tok"}).status_code == 200


def test_search_grep_and_replace_api(config_dir: Path, sample_git_repo: Path) -> None:
    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
        },
    )

    # Project-wide grep (case-insensitive)
    grep_res = client.post("/api/search/grep", json={"query": "leafgit", "case_sensitive": False})
    assert grep_res.status_code == 200
    data = grep_res.json()
    assert data["total_matches"] == 1
    assert data["matches"][0]["path"] == "main.tex"
    assert data["matches"][0]["line"] == 3

    # Single-file regex grep
    rx_res = client.post(
        "/api/search/grep",
        json={"query": r"smith\d{4}", "regex": True, "file_path": "refs.bib"},
    )
    assert rx_res.status_code == 200
    assert rx_res.json()["total_matches"] == 1

    # Invalid regex -> 400
    assert (
        client.post("/api/search/grep", json={"query": "[unclosed", "regex": True}).status_code
        == 400
    )

    # Replace in single file
    rep_res = client.post(
        "/api/search/replace",
        json={
            "query": "LeafGit",
            "replacement": "LeafGitPro",
            "case_sensitive": True,
            "file_path": "main.tex",
        },
    )
    assert rep_res.status_code == 200
    assert rep_res.json()["total_replacements"] == 1
    assert "LeafGitPro" in (sample_git_repo / "main.tex").read_text(encoding="utf-8")

    # Project-wide regex replace
    rep_all = client.post(
        "/api/search/replace",
        json={"query": r"2025", "replacement": "2026", "regex": True},
    )
    assert rep_all.status_code == 200
    assert rep_all.json()["files_modified"] == ["refs.bib"]
    assert "2026" in (sample_git_repo / "refs.bib").read_text(encoding="utf-8")

    # Invalid regex on replace -> 400
    assert (
        client.post(
            "/api/search/replace", json={"query": "[bad", "replacement": "x", "regex": True}
        ).status_code
        == 400
    )


def test_bib_reference_manager_api(
    config_dir: Path, sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from leafgit import bib_manager

    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
        },
    )

    # List references
    res_list = client.get("/api/bib")
    assert res_list.status_code == 200
    assert len(res_list.json()["entries"]) == 1
    assert res_list.json()["entries"][0]["cite_key"] == "smith2025"

    # Search Google Scholar (mocked)
    fake_scholar = MagicMock()
    fake_scholar.search_and_fetch_bibtex.return_value = bib_manager.ScholarResult(
        title="Attention Is All You Need",
        bibtex=(
            "@inproceedings{vaswani2017,\n  title={Attention Is All You Need},\n  year={2017}\n}"
        ),
        scholar_url="https://scholar.google.com/scholar?q=Attention",
        paper_url="https://arxiv.org/abs/1706.03762",
    )
    monkeypatch.setattr(bib_manager, "ScholarBibClient", lambda **kw: fake_scholar)

    res_search = client.post("/api/bib/search", json={"query": "Attention"})
    assert res_search.status_code == 200
    assert "vaswani2017" in res_search.json()["bibtex"]

    # Add & invalid BibTeX
    res_add = client.post(
        "/api/bib/add",
        json={"bib_file": "refs.bib", "raw_bibtex": res_search.json()["bibtex"]},
    )
    assert res_add.status_code == 200
    assert res_add.json()["cite_key"] == "vaswani2017"
    assert client.post("/api/bib/add", json={"raw_bibtex": "bad"}).status_code == 400

    # Normalize local & Scholar rate-limit 429
    res_norm = client.post("/api/bib/normalize", json={"sync_scholar": False})
    assert res_norm.status_code == 200
    assert res_norm.json()["total"] == 2

    fake_scholar.search_and_fetch_bibtex.return_value = None
    assert client.post("/api/bib/search", json={"query": "missing"}).status_code == 404

    fake_scholar.search_and_fetch_bibtex.side_effect = bib_manager.ScholarRateLimitError("429")
    assert client.post("/api/bib/search", json={"query": "rate"}).status_code == 429
    assert client.post("/api/bib/normalize", json={"sync_scholar": True}).status_code == 429

    # Delete existing & missing
    assert client.delete("/api/bib/vaswani2017").status_code == 200
    assert client.delete("/api/bib/vaswani2017").status_code == 404


def test_materials_orchestra_and_bib_reader_api(
    config_dir: Path, sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from leafgit import bib_manager

    app = web_app_module.create_app(config_dir=config_dir)
    client = TestClient(app)
    client.post(
        "/api/projects",
        json={
            "name": "paper1",
            "local_path": str(sample_git_repo),
            "overleaf_id": "ol_123",
        },
    )

    # Materials list, text save, upload, read, delete, error handling
    assert client.get("/api/materials").status_code == 200
    assert client.get("/api/materials", params={"kind": "bad"}).status_code == 400
    assert (
        client.post(
            "/api/materials/text",
            json={"kind": "idea", "name": "01_idea_summary.md", "content": "# My Idea"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/materials/text",
            json={"kind": "bad", "name": "x.md", "content": "x"},
        ).status_code
        == 400
    )
    up_res = client.post(
        "/api/materials/upload",
        params={"kind": "experiment"},
        files={"file": ("exp1.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert up_res.status_code == 200
    assert (
        client.post(
            "/api/materials/upload",
            params={"kind": "bad"},
            files={"file": ("x.csv", b"1", "text/csv")},
        ).status_code
        == 400
    )
    read_m = client.get("/api/materials/content", params={"kind": "experiment", "name": "exp1.csv"})
    assert read_m.status_code == 200 and "1,2" in read_m.json()["content"]
    assert (
        client.get(
            "/api/materials/content", params={"kind": "experiment", "name": "nope.csv"}
        ).status_code
        == 404
    )
    assert (
        client.get("/api/materials/content", params={"kind": "bad", "name": "x.csv"}).status_code
        == 400
    )
    assert client.delete("/api/materials/experiment/exp1.csv").status_code == 200
    assert client.delete("/api/materials/experiment/exp1.csv").status_code == 404
    assert client.delete("/api/materials/bad/exp1.csv").status_code == 400

    # PaperOrchestra REST APIs
    assert client.get("/api/orchestra/status").json()["state"]["current_stage"] == "materials"
    assert client.post("/api/orchestra/outline", json={"title": "Test Paper"}).status_code == 200
    assert (
        client.post(
            "/api/orchestra/review",
            json={"verdict": "improvement", "feedback": "Great", "score": 9.0},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/orchestra/review", json={"verdict": "invalid", "feedback": "x"}
        ).status_code
        == 400
    )
    assert client.post("/api/orchestra/reset").json()["state"]["current_stage"] == "materials"

    # Official Bib enrich, read, verify
    fake_reader = MagicMock()
    fake_reader.enrich_bib.return_value = {"total": 1, "enriched": ["smith2025"]}
    fake_reader.read_paper.return_value = {"cite_key": "smith2025", "abstract": "Hello"}
    fake_reader.load_knowledge.return_value = {"smith2025": {"citation_count": 10, "tldr": "T"}}
    monkeypatch.setattr(bib_manager, "PaperReader", lambda _p: fake_reader)

    assert client.post("/api/bib/enrich").json()["enriched"] == ["smith2025"]
    assert client.get("/api/bib/smith2025/read").json()["abstract"] == "Hello"
    assert client.get("/api/bib/verify").json()["all_valid"] is True


def test_desktop_routes_api(config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from leafgit.desktop import Desktop

    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    client = TestClient(web_app_module.create_app(config_dir=config_dir))

    # No desktop session -> nothing that needs a window can start.
    assert client.get("/api/host/status").json() == {"bridge": False}
    assert client.post("/api/auth/browser-login", json={"provider": "overleaf"}).status_code == 503
    assert client.post("/api/host/open-project", json={}).status_code == 503
    assert client.post("/api/auth/browser-login", json={"provider": "gitlab"}).status_code == 422
    assert client.get("/api/auth/browser-login/gitlab").status_code == 422
    assert client.get("/api/auth/browser-login/overleaf").json()["state"] == "idle"
    assert client.get("/api/host/open-project").json()["state"] == "idle"

    monkeypatch.setenv("DISPLAY", ":0")
    started: list[tuple[str, ...]] = []
    monkeypatch.setattr(Desktop, "browser_login", lambda self, p: started.append(("login", p)))
    monkeypatch.setattr(Desktop, "_open_project", lambda self, *a: started.append(a))
    assert client.get("/api/host/status").json() == {"bridge": True}
    login = client.post("/api/auth/browser-login", json={"provider": "overleaf"})
    assert (login.status_code, login.json()["state"]) == (202, "pending")
    assert client.post("/api/auth/browser-login", json={"provider": "overleaf"}).status_code == 503
    body = {"path": "/work/paper", "name": "paper1", "overleaf_id": "ol123"}
    assert client.post("/api/host/open-project", json=body).status_code == 202
    assert client.post("/api/host/open-project", json={}).status_code == 503
    for _ in range(500):
        if len(started) == 2:
            break
        time.sleep(0.01)
    assert sorted(started) == [("/work/paper", "paper1", "ol123"), ("login", "overleaf")]

    # Sample MCP configs point directly at Streamable HTTP /mcp?agent=...
    configs = client.get("/api/mcp/tools").json()["configs"]
    for key, agent in (
        ("sse_claude", "claude"),
        ("sse_agy", "agy"),
        ("sse_codex", "codex"),
    ):
        server_cfg = json.loads(configs[key])["mcpServers"]["leafgit"]
        assert server_cfg["type"] == "http"
        assert server_cfg["url"] == f"http://127.0.0.1:8765/mcp?agent={agent}"


def test_folders_for_choosing_a_project(config_dir: Path, tmp_path: Path) -> None:
    (tmp_path / "paper" / ".git").mkdir(parents=True)
    client = TestClient(web_app_module.create_app(config_dir=config_dir))
    found = client.get("/api/host/folders", params={"path": str(tmp_path)}).json()
    assert {"name": "paper", "path": str(tmp_path / "paper"), "git": True} in found["folders"]
    assert client.get("/api/host/folders", params={"path": "relative"}).status_code == 400
    locked = TestClient(web_app_module.create_app(config_dir=config_dir, auth_token="t"))
    assert locked.get("/api/host/folders").status_code == 401


def test_clean_endpoint_deletes_build_files(config_dir: Path, sample_git_repo: Path) -> None:
    client = TestClient(web_app_module.create_app(config_dir=config_dir))
    client.post("/api/projects", json={"name": "paper1", "local_path": str(sample_git_repo)})
    (sample_git_repo / "main.aux").write_text("stale", encoding="utf-8")

    done = client.post("/api/clean").json()

    assert done["count"] == 1 and "main.aux" in done["removed"]
    assert not (sample_git_repo / "main.aux").exists()
