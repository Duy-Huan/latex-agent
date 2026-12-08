"""`/api/hosts`: the projects of this machine and of its servers, for the project picker.

Shared by the Web UI server and the relay (leafgit/relay.py), so both answer on this machine.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel

from leafgit import __version__
from leafgit.git_ops import GitError, GitManager
from leafgit.registry import ProjectRegistry, get_default_config_dir

Service = Literal["overleaf", "notebooklm"]


class AddHostRequest(BaseModel):
    name: str
    address: str
    user: str
    network: Literal["tailscale", "zerotier", "manual"] = "manual"
    toolbox: str = "ai-agents"


def _remote() -> Any:
    return importlib.import_module("leafgit.remote")


def _call(function: str, *args: Any) -> Any:
    """Run a function of leafgit.remote; its errors are messages for the user."""
    remote = _remote()
    try:
        return getattr(remote, function)(*args)
    except remote.RemoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _local_projects(config_dir: Path) -> list[dict[str, Any]]:
    registry = ProjectRegistry(config_dir=config_dir)
    active = registry.get_active()
    projects = []
    for project in registry.list_projects():
        branch, changes = "", None
        try:
            status = GitManager(project.path).status()
            branch = status.branch
            changes = len({*status.modified, *status.untracked, *status.staged})
        except (GitError, OSError):
            pass  # a moved or broken repository is still listed
        projects.append(
            {
                "name": project.name,
                "path": project.local_path,
                "branch": branch,
                "changes": changes,
                "active": active is not None and active.name == project.name,
                "cached": False,
            }
        )
    return projects


def hosts_router(
    config_dir: Path | None = None,
    here: str = "local",
    local_url: Callable[[Request], str] = lambda request: str(request.base_url).rstrip("/"),
) -> APIRouter:
    """`here` names the server whose pages this process shows ("local": this machine)."""
    router = APIRouter(prefix="/api/hosts")

    def _config_dir() -> Path:
        return config_dir or get_default_config_dir()

    def _describe(remote_host: Any) -> dict[str, Any]:
        remote = _remote()
        entry = {**asdict(remote_host), "connected": False, "error": "", "projects": []}
        try:
            entry.update(remote.status(_config_dir(), remote_host.name))
            entry["projects"] = remote.remote_projects(_config_dir(), remote_host.name)
        except remote.RemoteError as exc:
            entry["error"] = str(exc)  # one unreachable server must not hide the others
        return entry

    @router.get("")
    def list_hosts(request: Request) -> dict[str, Any]:
        remotes = _call("list_remotes", _config_dir())
        with ThreadPoolExecutor(max_workers=8) as pool:  # each server may be slow to answer
            described = list(pool.map(_describe, remotes))
        local = {
            "url": local_url(request),
            "version": __version__,
            "projects": _local_projects(_config_dir()),
        }
        return {"here": here, "local": local, "remotes": described}

    @router.post("/scan")
    def scan() -> dict[str, Any]:
        return {"found": _call("scan")}

    @router.post("", status_code=201)
    def add_host(req: AddHostRequest) -> dict[str, Any]:
        if req.name == "local":
            raise HTTPException(status_code=400, detail="'local' means this machine.")
        added = _call(
            "add_remote",
            _config_dir(),
            req.name,
            req.address,
            req.user,
            req.network,
            req.toolbox,
        )
        return asdict(added)

    @router.post("/{name}/connect")
    def connect(name: str) -> dict[str, Any]:
        return dict(_call("connect", _config_dir(), name))

    def _stop(function: str, name: str, tasks: BackgroundTasks) -> dict[str, str]:
        # Stopping the server this page comes through ends this process: answer first.
        if name == here:
            tasks.add_task(_call, function, _config_dir(), name)
        else:
            _call(function, _config_dir(), name)
        return {"name": name}

    @router.post("/{name}/disconnect")
    def disconnect(name: str, tasks: BackgroundTasks) -> dict[str, str]:
        return _stop("disconnect", name, tasks)

    # Sign-ins use the Firefox of this machine, so they are answered here as well.
    @router.post("/{name}/login/{provider}", status_code=202)
    def login(name: str, provider: Service) -> dict[str, str]:
        from leafgit.desktop import Desktop, DesktopError

        _call("get_remote", _config_dir(), name)
        try:
            Desktop(_config_dir()).start_server_login(provider, name)
        except DesktopError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"provider": provider, "state": "pending"}

    @router.get("/{name}/login/{provider}")
    def login_status(name: str, provider: Service) -> dict[str, Any]:
        from leafgit.desktop import Desktop, login_key

        _call("get_remote", _config_dir(), name)
        return {"provider": provider, **Desktop(_config_dir()).status(login_key(provider, name))}

    @router.delete("/{name}")
    def remove(name: str, tasks: BackgroundTasks) -> dict[str, str]:
        return _stop("remove_remote", name, tasks)

    return router
