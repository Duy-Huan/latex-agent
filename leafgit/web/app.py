"""FastAPI backend for LeafGit Web IDE, PDF preview, Git/Overleaf sync, and WebSocket events."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from leafgit.compiler import LatexCompiler
from leafgit.event_bus import EventBus, SyncEvent
from leafgit.git_ops import GitManager
from leafgit.overleaf_wrapper import IGNORED_DIRS, OverleafAuthError, OverleafClient
from leafgit.registry import (
    LatexEngine,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    ProjectRegistry,
)

STATIC_DIR = Path(__file__).parent / "static"


class AddProjectRequest(BaseModel):
    name: str
    local_path: str
    overleaf_id: str
    main_tex: str = "main.tex"
    engine: LatexEngine = "pdflatex"


class SaveFileRequest(BaseModel):
    path: str
    content: str


class CompileRequest(BaseModel):
    engine: str | None = None


class GitCommitRequest(BaseModel):
    message: str
    push: bool = True


class OverleafPullRequest(BaseModel):
    auto_backup: bool = True


class OverleafLoginRequest(BaseModel):
    cookie: str


class McpCallRequest(BaseModel):
    tool: str
    arguments: dict[str, Any] = {}


class Sync3WayRequest(BaseModel):
    dry_run: bool = False
    push_github: bool = True


class DaemonStartRequest(BaseModel):
    interval_seconds: int = 300
    push_github: bool = True


class GrepRequest(BaseModel):
    query: str
    regex: bool = False
    case_sensitive: bool = False
    file_path: str | None = None


class ReplaceRequest(BaseModel):
    query: str
    replacement: str
    regex: bool = False
    case_sensitive: bool = False
    file_path: str | None = None


class BibSearchRequest(BaseModel):
    query: str
    proxy: str | None = None


class BibAddRequest(BaseModel):
    bib_file: str = "refs.bib"
    raw_bibtex: str


class BibNormalizeRequest(BaseModel):
    bib_file: str = "refs.bib"
    sync_scholar: bool = True
    cite_key: str | None = None
    proxy: str | None = None


def _safe_path(root: Path, rel_path: str) -> Path:
    resolved_root = root.resolve()
    target = (resolved_root / rel_path).resolve()
    if not target.is_relative_to(resolved_root):
        raise HTTPException(status_code=400, detail="Path escapes project directory.")
    return target


def _compile_search_pattern(query: str, regex: bool, case_sensitive: bool) -> Any:
    import re

    flags = 0 if case_sensitive else re.IGNORECASE
    pattern_str = query if regex else re.escape(query)
    try:
        return re.compile(pattern_str, flags)
    except re.error as exc:
        raise HTTPException(status_code=400, detail=f"Invalid regex: {exc}") from exc


def _iter_text_files(root: Path, file_path: str | None = None) -> list[Path]:
    from leafgit.overleaf_wrapper import TEXT_SUFFIXES

    if file_path is not None:
        target = _safe_path(root, file_path)
        return [target] if target.is_file() else []
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            files.append(path)
    return files


def create_app(config_dir: Path | None = None, auth_token: str | None = None) -> FastAPI:
    """Application factory for the LeafGit FastAPI Web IDE server."""
    import os

    from fastapi import Request
    from fastapi.responses import JSONResponse

    from leafgit.sync_engine import AutoSyncDaemon, SyncEngine

    fastapi_app = FastAPI(title="LeafGit Web IDE & Sync Dashboard", version="0.3.0")
    bus = EventBus(config_dir=config_dir)
    daemon = AutoSyncDaemon(
        config_dir=config_dir,
        event_bus=bus,
        overleaf_client_factory=lambda: OverleafClient(),
    )
    resolved_token = auth_token if auth_token is not None else os.environ.get("LEAFGIT_AUTH_TOKEN")

    @fastapi_app.middleware("http")
    async def auth_middleware(request: Request, call_next: Any) -> Any:
        if resolved_token and request.url.path.startswith("/api/"):
            bearer = request.headers.get("authorization", "")
            header_tok = request.headers.get("x-leafgit-token", "")
            query_tok = request.query_params.get("token", "")
            valid = (
                bearer == f"Bearer {resolved_token}"
                or header_tok == resolved_token
                or query_tok == resolved_token
            )
            if not valid:
                return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        return await call_next(request)

    def _registry() -> ProjectRegistry:
        return ProjectRegistry(config_dir=config_dir)

    def _active_project() -> Any:
        try:
            return _registry().get_project()
        except ProjectNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @fastapi_app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))

    @fastapi_app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        reg = _registry()
        active = reg.get_active()
        return {
            "active_project": active.name if active else None,
            "projects": [p.model_dump() for p in reg.list_projects()],
        }

    @fastapi_app.post("/api/projects", status_code=201)
    def add_project(req: AddProjectRequest) -> dict[str, Any]:
        reg = _registry()
        try:
            proj = reg.add_project(
                name=req.name,
                local_path=req.local_path,
                overleaf_id=req.overleaf_id,
                main_tex=req.main_tex,
                engine=req.engine,
            )
        except ProjectAlreadyExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return proj.model_dump()

    @fastapi_app.post("/api/projects/{name}/activate")
    def activate_project(name: str) -> dict[str, Any]:
        reg = _registry()
        try:
            proj = reg.set_active(name)
        except ProjectNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        bus.publish_sync(
            SyncEvent(
                event_type="project_switched", project=proj.name, message=f"Switched to {name}"
            )
        )
        return proj.model_dump()

    @fastapi_app.delete("/api/projects/{name}")
    def delete_project(name: str) -> dict[str, str]:
        reg = _registry()
        try:
            reg.remove_project(name)
        except ProjectNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"removed": name}

    @fastapi_app.get("/api/files")
    def list_files() -> dict[str, Any]:
        proj = _active_project()
        root = proj.path
        items: list[dict[str, Any]] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if any(part in IGNORED_DIRS for part in rel.parts):
                continue
            items.append({"path": rel.as_posix(), "size": path.stat().st_size})
        return {"project": proj.name, "main_tex": proj.main_tex, "files": items}

    @fastapi_app.get("/api/files/content")
    def read_file(path: str = Query(...)) -> dict[str, str]:
        proj = _active_project()
        target = _safe_path(proj.path, path)
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {path}")
        return {"path": path, "content": target.read_text(encoding="utf-8", errors="replace")}

    @fastapi_app.put("/api/files/content")
    def save_file(req: SaveFileRequest) -> dict[str, Any]:
        proj = _active_project()
        target = _safe_path(proj.path, req.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(req.content, encoding="utf-8")
        bus.publish_sync(
            SyncEvent(
                event_type="file_saved",
                project=proj.name,
                message=f"Saved {req.path}",
                payload={"path": req.path},
            )
        )
        return {"saved": req.path, "bytes": len(req.content.encode("utf-8"))}

    @fastapi_app.post("/api/search/grep")
    def search_grep(req: GrepRequest) -> dict[str, Any]:
        proj = _active_project()
        pattern = _compile_search_pattern(req.query, req.regex, req.case_sensitive)
        matches: list[dict[str, Any]] = []
        for path in _iter_text_files(proj.path, req.file_path):
            rel = path.relative_to(proj.path).as_posix()
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
            ):
                m = pattern.search(line)
                if m:
                    matches.append(
                        {
                            "path": rel,
                            "line": lineno,
                            "column": m.start() + 1,
                            "text": line.strip(),
                        }
                    )
        return {"query": req.query, "total_matches": len(matches), "matches": matches}

    @fastapi_app.post("/api/search/replace")
    def search_replace(req: ReplaceRequest) -> dict[str, Any]:
        proj = _active_project()
        pattern = _compile_search_pattern(req.query, req.regex, req.case_sensitive)
        files_modified: list[str] = []
        total_replacements = 0
        for path in _iter_text_files(proj.path, req.file_path):
            original = path.read_text(encoding="utf-8", errors="replace")
            updated, count = pattern.subn(req.replacement, original)
            if count > 0:
                path.write_text(updated, encoding="utf-8")
                files_modified.append(path.relative_to(proj.path).as_posix())
                total_replacements += count
        if files_modified:
            bus.publish_sync(
                SyncEvent(
                    event_type="file_saved",
                    project=proj.name,
                    message=(
                        f"Replaced {total_replacements} occurrence(s) "
                        f"in {len(files_modified)} file(s)"
                    ),
                    payload={"files": files_modified, "count": total_replacements},
                )
            )
        return {
            "files_modified": files_modified,
            "total_replacements": total_replacements,
        }

    @fastapi_app.post("/api/compile")
    def compile_project(req: CompileRequest) -> dict[str, Any]:
        proj = _active_project()
        res = LatexCompiler().compile(
            project_dir=proj.path,
            main_tex=proj.main_tex,
            engine=req.engine or proj.engine,
        )
        bus.publish_sync(
            SyncEvent(
                event_type="compile_finished",
                project=proj.name,
                message="Compiled successfully" if res.success else "Compilation failed",
                payload={"success": res.success, "duration_ms": res.duration_ms},
            )
        )
        return res.model_dump()

    @fastapi_app.get("/api/pdf")
    def get_pdf() -> FileResponse:
        proj = _active_project()
        pdf_path = (proj.path / proj.main_tex).with_suffix(".pdf")
        if not pdf_path.exists():
            raise HTTPException(status_code=404, detail="Compiled PDF not found. Compile first.")
        return FileResponse(pdf_path, media_type="application/pdf", filename=pdf_path.name)

    @fastapi_app.get("/api/git/status")
    def git_status() -> dict[str, Any]:
        proj = _active_project()
        gm = GitManager(proj.path)
        return {
            "project": proj.name,
            "status": gm.status().model_dump(),
            "diff": gm.diff(),
            "log": gm.log(limit=15),
        }

    @fastapi_app.get("/api/git/tree")
    def git_tree() -> dict[str, Any]:
        proj = _active_project()
        gm = GitManager(proj.path)
        bt = gm.branches_and_tags()
        return {
            "project": proj.name,
            **bt,
            "graph": gm.graph(limit=25),
            "worktree_tree": gm.worktree_tree(),
        }

    @fastapi_app.post("/api/git/commit")
    def git_commit(req: GitCommitRequest) -> dict[str, Any]:
        proj = _active_project()
        gm = GitManager(proj.path)
        sha = gm.commit(req.message, add_all=True)
        if req.push:
            gm.push()
        bus.publish_sync(
            SyncEvent(
                event_type="git_commit",
                project=proj.name,
                message=f"Committed {sha or 'clean'}",
                payload={"commit": sha, "pushed": req.push},
            )
        )
        return {"commit": sha, "pushed": req.push}

    @fastapi_app.post("/api/overleaf/pull")
    def overleaf_pull(req: OverleafPullRequest) -> dict[str, Any]:
        proj = _active_project()
        gm = GitManager(proj.path)
        backup_sha = gm.auto_backup("pre-pull") if req.auto_backup else None
        try:
            files = OverleafClient().pull(proj.overleaf_id, proj.path)
        except OverleafAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        bus.publish_sync(
            SyncEvent(
                event_type="overleaf_pull",
                project=proj.name,
                message=f"Pulled {len(files)} file(s) from Overleaf",
                payload={"files": files, "backup_commit": backup_sha},
            )
        )
        return {"backup_commit": backup_sha, "files": files}

    @fastapi_app.post("/api/overleaf/push")
    def overleaf_push() -> dict[str, Any]:
        proj = _active_project()
        files = OverleafClient().push(proj.overleaf_id, proj.path)
        bus.publish_sync(
            SyncEvent(
                event_type="overleaf_push",
                project=proj.name,
                message=f"Pushed {len(files)} file(s) to Overleaf",
                payload={"files": files},
            )
        )
        return {"files": files}

    @fastapi_app.post("/api/overleaf/login")
    def overleaf_login(req: OverleafLoginRequest) -> dict[str, Any]:
        return OverleafClient().login_cookie(req.cookie)

    @fastapi_app.get("/api/overleaf/parity")
    def overleaf_parity() -> dict[str, Any]:
        proj = _active_project()
        try:
            parity = OverleafClient().check_parity(proj.overleaf_id, proj.path)
        except OverleafAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return {"project": proj.name, **parity.model_dump()}

    @fastapi_app.post("/api/sync/3way")
    def sync_3way_api(req: Sync3WayRequest) -> dict[str, Any]:
        proj = _active_project()
        engine = SyncEngine(
            repo_path=proj.path,
            overleaf_id=proj.overleaf_id,
            project_name=proj.name,
            overleaf_client=OverleafClient(),
            event_bus=bus,
        )
        try:
            if req.dry_run:
                return {"project": proj.name, "dry_run": True, **engine.dry_run_plan().model_dump()}
            return engine.sync_bidirectional(push_github=req.push_github).model_dump()
        except OverleafAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @fastapi_app.get("/api/daemon/status")
    def daemon_status() -> dict[str, Any]:
        return daemon.status()

    @fastapi_app.post("/api/daemon/start")
    async def daemon_start(req: DaemonStartRequest) -> dict[str, Any]:
        daemon.start(interval_seconds=req.interval_seconds, push_github=req.push_github)
        return daemon.status()

    @fastapi_app.post("/api/daemon/stop")
    async def daemon_stop() -> dict[str, Any]:
        await daemon.stop()
        return daemon.status()

    @fastapi_app.get("/api/bib")
    def bib_list_api(bib_file: str = Query("refs.bib")) -> dict[str, Any]:
        from leafgit.bib_manager import BibManager

        proj = _active_project()
        bib_files = [
            p.relative_to(proj.path).as_posix()
            for p in sorted(proj.path.rglob("*.bib"))
            if not any(part in IGNORED_DIRS for part in p.relative_to(proj.path).parts)
        ]
        target = _safe_path(proj.path, bib_file)
        entries = BibManager().list_entries(target)
        return {
            "project": proj.name,
            "bib_file": bib_file,
            "bib_files": bib_files or [bib_file],
            "entries": [e.model_dump() for e in entries],
        }

    @fastapi_app.post("/api/bib/search")
    def bib_search_api(req: BibSearchRequest) -> dict[str, Any]:
        from leafgit.bib_manager import ScholarBibClient, ScholarRateLimitError

        client = ScholarBibClient(proxy=req.proxy)
        try:
            res = client.search_and_fetch_bibtex(req.query)
        except ScholarRateLimitError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        if res is None:
            raise HTTPException(
                status_code=404, detail="No matching paper found on Google Scholar."
            )
        return res.model_dump()

    @fastapi_app.post("/api/bib/add")
    def bib_add_api(req: BibAddRequest) -> dict[str, Any]:
        from leafgit.bib_manager import BibManager

        proj = _active_project()
        target = _safe_path(proj.path, req.bib_file)
        try:
            entry = BibManager().add_entry(target, req.raw_bibtex)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        bus.publish_sync(
            SyncEvent(
                event_type="bib_updated",
                project=proj.name,
                message=f"Added reference '{entry.cite_key}' to {req.bib_file}",
                payload={"cite_key": entry.cite_key},
            )
        )
        return entry.model_dump()

    @fastapi_app.post("/api/bib/normalize")
    def bib_normalize_api(req: BibNormalizeRequest) -> dict[str, Any]:
        from leafgit.bib_manager import BibManager, ScholarBibClient, ScholarRateLimitError

        proj = _active_project()
        target = _safe_path(proj.path, req.bib_file)
        mgr = BibManager(scholar_client=ScholarBibClient(proxy=req.proxy))
        try:
            report = mgr.normalize_file(
                target, sync_scholar=req.sync_scholar, cite_key=req.cite_key
            )
        except ScholarRateLimitError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        bus.publish_sync(
            SyncEvent(
                event_type="bib_updated",
                project=proj.name,
                message=f"Normalized {report['total']} reference(s) in {req.bib_file}",
                payload=report,
            )
        )
        return report

    @fastapi_app.delete("/api/bib/{cite_key}")
    def bib_delete_api(cite_key: str, bib_file: str = Query("refs.bib")) -> dict[str, str]:
        from leafgit.bib_manager import BibManager

        proj = _active_project()
        target = _safe_path(proj.path, bib_file)
        if not BibManager().delete_entry(target, cite_key):
            raise HTTPException(status_code=404, detail=f"Reference '{cite_key}' not found.")
        return {"deleted": cite_key}

    @fastapi_app.get("/api/mcp/tools")
    def mcp_tools() -> dict[str, Any]:
        import json

        from leafgit.mcp_server import get_mcp_tools_manifest

        podman_cfg = {
            "mcpServers": {
                "leafgit": {
                    "command": "podman",
                    "args": ["exec", "-i", "leafgit", "lgit", "mcp"],
                }
            }
        }
        local_cfg = {
            "mcpServers": {
                "leafgit": {
                    "command": "lgit",
                    "args": ["mcp"],
                }
            }
        }
        return {
            "server_name": "leafgit",
            "transport": "stdio",
            "tools": get_mcp_tools_manifest(),
            "configs": {
                "podman": json.dumps(podman_cfg, indent=2),
                "local": json.dumps(local_cfg, indent=2),
            },
        }

    @fastapi_app.post("/api/mcp/call")
    def mcp_call(req: McpCallRequest) -> dict[str, Any]:
        import os

        from leafgit.mcp_server import invoke_mcp_tool

        prev_cfg = os.environ.get("LEAFGIT_CONFIG_DIR")
        if config_dir is not None:
            os.environ["LEAFGIT_CONFIG_DIR"] = str(config_dir)
        try:
            result = invoke_mcp_tool(req.tool, req.arguments)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (TypeError, ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            if config_dir is not None:
                if prev_cfg is None:
                    os.environ.pop("LEAFGIT_CONFIG_DIR", None)
                else:
                    os.environ["LEAFGIT_CONFIG_DIR"] = prev_cfg

        bus.publish_sync(
            SyncEvent(
                event_type="mcp_tool_called",
                project=None,
                message=f"MCP tool '{req.tool}' executed from Web UI",
                payload={"tool": req.tool},
            )
        )
        return {"tool": req.tool, "result": result}

    @fastapi_app.get("/api/events")
    def get_events(limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        return {"events": [e.model_dump() for e in bus.recent_events(limit=limit)]}

    @fastapi_app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        await websocket.accept()
        queue = bus.subscribe()
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event.model_dump())
        finally:
            bus.unsubscribe(queue)

    return fastapi_app


app = create_app()
