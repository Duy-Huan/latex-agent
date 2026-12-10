"""`/api/conflicts`: the Web UI's conflict resolver for the active paper.

Applying is the author's decision; MCP has no tool for it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from leafgit import conflicts as cf
from leafgit.event_bus import EventBus
from leafgit.overleaf_wrapper import OverleafClient
from leafgit.sync_engine import SyncEngine


class PreviewRequest(BaseModel):
    source: cf.Source
    token: str
    choices: dict[str, cf.Choice] = {}


class ApplyRequest(PreviewRequest):
    push_github: bool = False


def conflicts_router(
    active_project: Callable[[], Any], bus: EventBus, overleaf: Callable[[], OverleafClient]
) -> APIRouter:
    router = APIRouter(prefix="/api/conflicts")

    def _engine() -> SyncEngine:
        proj = active_project()
        return SyncEngine(proj.path, proj.overleaf_id, proj.name, overleaf(), bus)

    def _call(action: Callable[[], Any]) -> Any:
        """Git and Overleaf errors are handled by the app; 409 asks the page to list again."""
        try:
            return action()
        except cf.ConflictMoved as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except cf.ConflictError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("")
    def list_conflicts(source: cf.Source | None = None) -> Any:
        return _call(lambda: cf.describe(cf.scan(_engine(), source)))

    @router.post("/preview")
    def preview(req: PreviewRequest) -> Any:
        def run() -> dict[str, Any]:
            found = cf.scan(_engine(), req.source)
            if found.token != req.token:
                raise cf.ConflictMoved("A side changed since the conflicts were listed.")
            return {"files": cf.preview(found, req.choices)}

        return _call(run)

    @router.post("/apply")
    def apply(req: ApplyRequest) -> Any:
        return _call(
            lambda: cf.apply(
                _engine(), req.token, req.choices, req.source, push_github=req.push_github
            )
        )

    return router
