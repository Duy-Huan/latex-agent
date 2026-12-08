"""`/api/issues`: the Revision Tickets of the active paper, for the Web UI's Issues tab.

Approving and rejecting are the author's; MCP has no tool for either.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class NewIssueRequest(BaseModel):
    source: str
    type: Literal["minor-wording", "major-method", "new-exp", "figure"]
    target: str
    request: str = ""
    conflicts_with: list[str] = []
    depends_on: list[str] = []


class GuidanceRequest(BaseModel):
    text: str


class RejectRequest(BaseModel):
    note: str


def issues_router(active_project: Callable[[], Any]) -> APIRouter:
    router = APIRouter(prefix="/api/issues")

    def _call(action: Callable[[Any], Any]) -> Any:
        """Run an action on the ticket store; its errors are messages for the user."""
        issues = importlib.import_module("leafgit.issues")
        try:
            return action(issues.IssueStore(active_project().path))
        except issues.IssueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _ticket(store: Any, issue: Any) -> dict[str, Any]:
        return {**asdict(issue), "open_conflicts": store.open_conflicts(issue.id)}

    @router.get("")
    def list_issues(status: str | None = None, source: str | None = None) -> Any:
        return _call(
            lambda store: {
                "issues": [_ticket(store, i) for i in store.list(status=status, source=source)]
            }
        )

    @router.post("", status_code=201)
    def create_issue(req: NewIssueRequest) -> Any:
        return _call(lambda store: asdict(store.create(**req.model_dump())))

    @router.get("/{issue_id}")
    def get_issue(issue_id: str) -> Any:
        return _call(lambda store: _ticket(store, store.get(issue_id)))

    @router.get("/{issue_id}/diff")
    def issue_diff(issue_id: str) -> Any:
        return _call(lambda store: {"diff": store.diff(issue_id)})

    @router.put("/{issue_id}/guidance")
    def set_guidance(issue_id: str, req: GuidanceRequest) -> Any:
        return _call(lambda store: asdict(store.set_guidance(issue_id, req.text)))

    @router.post("/{issue_id}/approve")
    def approve_issue(issue_id: str) -> Any:
        return _call(lambda store: asdict(store.approve(issue_id)))

    @router.post("/{issue_id}/reject")
    def reject_issue(issue_id: str, req: RejectRequest) -> Any:
        return _call(lambda store: asdict(store.reject(issue_id, req.note)))

    return router
