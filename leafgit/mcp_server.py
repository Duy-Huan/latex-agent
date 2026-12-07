"""FastMCP server exposing LeafGit LaTeX, GitHub, and Overleaf tools to AI Agents."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from leafgit.compiler import LatexCompiler
from leafgit.event_bus import EventBus, SyncEvent
from leafgit.git_ops import GitManager
from leafgit.overleaf_wrapper import OverleafClient
from leafgit.registry import ProjectConfig, ProjectRegistry

mcp = FastMCP("leafgit")


def _resolve_project(project: str | None = None) -> ProjectConfig:
    registry = ProjectRegistry()
    return registry.get_project(project)


def _safe_project_path(root: Path, rel_path: str) -> Path:
    resolved_root = root.resolve()
    target = (resolved_root / rel_path).resolve()
    if not target.is_relative_to(resolved_root):
        raise ValueError(f"Path '{rel_path}' resolves outside project root.")
    return target


@mcp.tool()
def list_projects() -> dict[str, Any]:
    """List all registered local LaTeX paper repositories and the active project."""
    registry = ProjectRegistry()
    active = registry.get_active()
    return {
        "active_project": active.name if active else None,
        "projects": [p.model_dump() for p in registry.list_projects()],
    }


@mcp.tool()
def switch_project(name: str) -> dict[str, Any]:
    """Switch the active LaTeX project by name."""
    registry = ProjectRegistry()
    proj = registry.set_active(name)
    return {"active_project": proj.name, "project": proj.model_dump()}


@mcp.tool()
def read_latex_file(rel_path: str, project: str | None = None) -> dict[str, Any]:
    """Read a LaTeX or BibTeX file from the active or specified project."""
    proj = _resolve_project(project)
    target = _safe_project_path(proj.path, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"File not found: {rel_path}")
    return {
        "project": proj.name,
        "path": rel_path,
        "content": target.read_text(encoding="utf-8"),
    }


@mcp.tool()
def write_latex_file(rel_path: str, content: str, project: str | None = None) -> dict[str, Any]:
    """Create or overwrite a LaTeX file inside the active or specified project."""
    proj = _resolve_project(project)
    target = _safe_project_path(proj.path, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    EventBus().publish_sync(
        SyncEvent(
            event_type="file_saved",
            project=proj.name,
            message=f"AI updated {rel_path}",
            payload={"path": rel_path},
        )
    )
    return {"project": proj.name, "path": rel_path, "bytes": len(content.encode("utf-8"))}


@mcp.tool()
def compile_project(project: str | None = None, engine: str | None = None) -> dict[str, Any]:
    """Compile the project locally using TeX Live and return compact error/warning diagnostics."""
    proj = _resolve_project(project)
    result = LatexCompiler().compile(
        project_dir=proj.path,
        main_tex=proj.main_tex,
        engine=engine or proj.engine,
    )
    EventBus().publish_sync(
        SyncEvent(
            event_type="compile_finished",
            project=proj.name,
            message="Compile succeeded" if result.success else "Compile failed",
            payload={"success": result.success, "error_count": len(result.errors)},
        )
    )
    return result.model_dump()


@mcp.tool()
def git_status_and_diff(project: str | None = None) -> dict[str, Any]:
    """Inspect local Git branch status, diff, and recent commits."""
    proj = _resolve_project(project)
    gm = GitManager(proj.path)
    return {
        "project": proj.name,
        "status": gm.status().model_dump(),
        "diff": gm.diff(),
        "recent_commits": gm.log(limit=5),
    }


@mcp.tool()
def git_commit_and_push(
    message: str, push_remote: bool = True, project: str | None = None
) -> dict[str, Any]:
    """Commit all local changes and optionally push to GitHub."""
    proj = _resolve_project(project)
    gm = GitManager(proj.path)
    commit_sha = gm.commit(message, add_all=True)
    pushed = False
    if push_remote:
        gm.push()
        pushed = True
    EventBus().publish_sync(
        SyncEvent(
            event_type="git_commit",
            project=proj.name,
            message=f"Committed {commit_sha or 'clean'}",
            payload={"commit": commit_sha, "pushed": pushed},
        )
    )
    return {"project": proj.name, "commit": commit_sha, "pushed": pushed}


@mcp.tool()
def sync_pull_overleaf(project: str | None = None, auto_backup: bool = True) -> dict[str, Any]:
    """Auto-backup local Git changes and pull latest files from Overleaf."""
    proj = _resolve_project(project)
    gm = GitManager(proj.path)
    backup_sha = gm.auto_backup("pre-pull") if auto_backup else None
    files = OverleafClient().pull(proj.overleaf_id, proj.path)
    EventBus().publish_sync(
        SyncEvent(
            event_type="overleaf_pull",
            project=proj.name,
            message=f"Pulled {len(files)} file(s) from Overleaf",
            payload={"files": files, "backup_commit": backup_sha},
        )
    )
    return {"project": proj.name, "backup_commit": backup_sha, "files": files}


@mcp.tool()
def sync_push_overleaf(project: str | None = None) -> dict[str, Any]:
    """Push local LaTeX and figure files to Overleaf, mirroring Git worktree deletions."""
    proj = _resolve_project(project)
    files = OverleafClient().push(proj.overleaf_id, proj.path)
    EventBus().publish_sync(
        SyncEvent(
            event_type="overleaf_push",
            project=proj.name,
            message=f"Pushed {len(files)} file(s) to Overleaf",
            payload={"files": files},
        )
    )
    return {"project": proj.name, "files": files}


@mcp.tool()
def check_worktree_parity(project: str | None = None) -> dict[str, Any]:
    """Verify exact 1-to-1 file parity between local Git worktree and remote Overleaf."""
    proj = _resolve_project(project)
    parity = OverleafClient().check_parity(proj.overleaf_id, proj.path)
    return {"project": proj.name, **parity.model_dump()}


@mcp.tool()
def sync_3way(
    project: str | None = None, push_github: bool = True, dry_run: bool = False
) -> dict[str, Any]:
    """Run safe 3-way Git merge bidirectional sync with Overleaf (or dry-run preview)."""
    from leafgit.sync_engine import SyncEngine

    proj = _resolve_project(project)
    engine = SyncEngine(
        repo_path=proj.path,
        overleaf_id=proj.overleaf_id,
        project_name=proj.name,
        overleaf_client=OverleafClient(),
    )
    if dry_run:
        return {"project": proj.name, "dry_run": True, **engine.dry_run_plan().model_dump()}
    return engine.sync_bidirectional(push_github=push_github).model_dump()


@mcp.tool()
def daemon_sync_once(project: str | None = None, push_github: bool = True) -> dict[str, Any]:
    """Trigger one background auto-sync cycle (safe 3-way merge + incremental push)."""
    result: dict[str, Any] = sync_3way(project=project, push_github=push_github, dry_run=False)
    return result


@mcp.tool()
def grep_project(
    query: str,
    regex: bool = False,
    case_sensitive: bool = False,
    project: str | None = None,
) -> dict[str, Any]:
    """Search/grep across all LaTeX and BibTeX files in the active project."""
    import re

    from leafgit.overleaf_wrapper import IGNORED_DIRS, TEXT_SUFFIXES

    proj = _resolve_project(project)
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(query if regex else re.escape(query), flags)
    matches: list[dict[str, Any]] = []
    for path in sorted(proj.path.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        rel = path.relative_to(proj.path)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        ):
            m = pattern.search(line)
            if m:
                matches.append(
                    {
                        "path": rel.as_posix(),
                        "line": lineno,
                        "column": m.start() + 1,
                        "text": line.strip(),
                    }
                )
    return {"project": proj.name, "total_matches": len(matches), "matches": matches}


@mcp.tool()
def list_references(bib_file: str = "refs.bib", project: str | None = None) -> dict[str, Any]:
    """List parsed BibTeX references with Google Scholar links from a .bib file."""
    from leafgit.bib_manager import BibManager

    proj = _resolve_project(project)
    bib_path = _safe_project_path(proj.path, bib_file)
    entries = BibManager().list_entries(bib_path)
    return {
        "project": proj.name,
        "bib_file": bib_file,
        "count": len(entries),
        "entries": [e.model_dump() for e in entries],
    }


@mcp.tool()
def normalize_references(
    bib_file: str = "refs.bib",
    sync_scholar: bool = False,
    cite_key: str | None = None,
    project: str | None = None,
) -> dict[str, Any]:
    """Normalize BibTeX formatting and optionally sync entries from Google Scholar."""
    from leafgit.bib_manager import BibManager

    proj = _resolve_project(project)
    bib_path = _safe_project_path(proj.path, bib_file)
    report = BibManager().normalize_file(bib_path, sync_scholar=sync_scholar, cite_key=cite_key)
    return {"project": proj.name, "bib_file": bib_file, **report}


MCP_TOOL_FUNCTIONS: dict[str, Any] = {
    "list_projects": list_projects,
    "switch_project": switch_project,
    "read_latex_file": read_latex_file,
    "write_latex_file": write_latex_file,
    "compile_project": compile_project,
    "git_status_and_diff": git_status_and_diff,
    "git_commit_and_push": git_commit_and_push,
    "sync_pull_overleaf": sync_pull_overleaf,
    "sync_push_overleaf": sync_push_overleaf,
    "check_worktree_parity": check_worktree_parity,
    "sync_3way": sync_3way,
    "daemon_sync_once": daemon_sync_once,
    "grep_project": grep_project,
    "list_references": list_references,
    "normalize_references": normalize_references,
}


def get_mcp_tools_manifest() -> list[dict[str, Any]]:
    """Return metadata and parameter schemas for all registered LeafGit MCP tools."""
    import inspect

    manifest: list[dict[str, Any]] = []
    for name, fn in MCP_TOOL_FUNCTIONS.items():
        sig = inspect.signature(fn)
        params: list[dict[str, Any]] = []
        for pname, param in sig.parameters.items():
            params.append(
                {
                    "name": pname,
                    "required": param.default is inspect.Parameter.empty,
                    "default": None if param.default is inspect.Parameter.empty else param.default,
                }
            )
        manifest.append(
            {
                "name": name,
                "description": (inspect.getdoc(fn) or "").strip(),
                "parameters": params,
            }
        )
    return manifest


def invoke_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> Any:
    """Invoke a registered LeafGit MCP tool by name with keyword arguments."""
    if tool_name not in MCP_TOOL_FUNCTIONS:
        raise KeyError(f"Unknown MCP tool: {tool_name}")
    fn = MCP_TOOL_FUNCTIONS[tool_name]
    return fn(**arguments)


def run_mcp_server() -> None:
    """Run the FastMCP server over stdio transport."""
    mcp.run(transport="stdio")
