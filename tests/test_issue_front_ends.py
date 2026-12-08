"""Revision Ticket MCP tools and `/api/issues`, with a fake `leafgit.issues`."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit import mcp_server
from leafgit.registry import ProjectRegistry
from leafgit.web.app import create_app

PAGE = (Path(__file__).parents[1] / "leafgit/web/static/index.html").read_text(encoding="utf-8")


class IssueError(RuntimeError):
    pass


@dataclass
class Issue:
    id: str
    source: str
    type: str
    status: str
    target: str
    conflicts_with: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    commit: str = ""
    request: str = ""
    guidance: str = ""
    response: str = ""
    note: str = ""


class FakeIssues(ModuleType):
    """The interface of leafgit.issues shared by the parallel workers."""

    Issue = Issue
    IssueError = IssueError

    def __init__(self) -> None:
        super().__init__("leafgit.issues")
        tickets: dict[str, Issue] = {}
        calls: list[str] = []
        self.tickets, self.calls = tickets, calls

        class IssueStore:
            def __init__(self, repo: Path) -> None:
                self.repo = repo

            def list(self, status: str | None = None, source: str | None = None) -> list[Issue]:
                return [
                    i
                    for i in tickets.values()
                    if status in (None, i.status) and source in (None, i.source)
                ]

            def get(self, id: str) -> Issue:
                if id not in tickets:
                    raise IssueError(f"No ticket {id}")
                return tickets[id]

            def create(
                self,
                source: str,
                type: str,
                target: str,
                request: str = "",
                conflicts_with: Any = (),
                depends_on: Any = (),
            ) -> Issue:
                number = f"REV-{len(tickets) + 1:03d}"
                tickets[number] = Issue(
                    number,
                    source,
                    type,
                    "open",
                    target,
                    list(conflicts_with),
                    list(depends_on),
                    request=request,
                )
                return tickets[number]

            def set_guidance(self, id: str, text: str) -> Issue:
                self.get(id).guidance = text
                return self.get(id)

            def start(self, id: str) -> Issue:
                calls.append(f"start {id}")
                self.get(id).status = "in_progress"
                return self.get(id)

            def submit_fix(self, id: str, commit: str, response: str) -> Issue:
                issue = self.get(id)
                issue.status, issue.commit, issue.response = "needs_review", commit, response
                return issue

            def approve(self, id: str) -> Issue:
                self.get(id).status = "resolved"
                return self.get(id)

            def reject(self, id: str, note: str) -> Issue:
                issue = self.get(id)
                issue.status, issue.note = "open", note
                return issue

            def open_conflicts(self, id: str) -> list[str]:
                issue = self.get(id)
                return [] if issue.guidance else issue.conflicts_with

            def diff(self, id: str) -> str:
                return f"[-old-]{{+new+}} {self.get(id).commit}"

        self.IssueStore = IssueStore


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeIssues:
    module = FakeIssues()
    monkeypatch.setitem(sys.modules, "leafgit.issues", module)
    return module


@pytest.fixture
def client(config_dir: Path, sample_git_repo: Path) -> Iterator[TestClient]:
    ProjectRegistry(config_dir=config_dir).add_project("paper", str(sample_git_repo), "local_only")
    yield TestClient(create_app(config_dir=config_dir))


NEW = {"source": "Reviewer #2", "type": "figure", "target": "main.tex#L1-L2"}


def test_rest_routes(client: TestClient, fake: FakeIssues) -> None:
    created = client.post("/api/issues", json={**NEW, "conflicts_with": ["REV-005"]})
    assert created.status_code == 201
    assert created.json()["id"] == "REV-001"

    listed = client.get("/api/issues").json()["issues"]
    assert listed[0]["open_conflicts"] == ["REV-005"]
    assert client.get("/api/issues", params={"status": "resolved"}).json()["issues"] == []
    assert client.get("/api/issues", params={"source": "Editor"}).json()["issues"] == []

    saved = client.put("/api/issues/REV-001/guidance", json={"text": "Keep both"})
    assert saved.json()["guidance"] == "Keep both"
    assert client.get("/api/issues/REV-001").json()["open_conflicts"] == []
    assert client.get("/api/issues/REV-001/diff").json()["diff"].startswith("[-old-]")

    rejected = client.post("/api/issues/REV-001/reject", json={"note": "shorter"})
    assert (rejected.json()["status"], rejected.json()["note"]) == ("open", "shorter")
    assert client.post("/api/issues/REV-001/approve").json()["status"] == "resolved"

    missing = client.get("/api/issues/REV-404")
    assert (missing.status_code, missing.json()["detail"]) == (400, "No ticket REV-404")
    assert client.post("/api/issues", json={**NEW, "type": "other"}).status_code == 422


def test_routes_reject_other_origins(client: TestClient, fake: FakeIssues) -> None:
    res = client.post("/api/issues/REV-001/approve", headers={"origin": "http://evil.example"})
    assert res.status_code == 403


def test_mcp_tools(client: TestClient, fake: FakeIssues) -> None:
    created = mcp_server.leafgit_issue_create(**NEW, request="Redraw it")  # type: ignore[arg-type]
    assert created["project"] == "paper"
    assert created["issue"]["request"] == "Redraw it"
    assert mcp_server.leafgit_issue_list(status="open")["issues"][0]["id"] == "REV-001"
    assert mcp_server.leafgit_issue_get("REV-001")["open_conflicts"] == []

    done = mcp_server.leafgit_issue_submit_fix("REV-001", "abc123", "We thank the reviewer")
    assert done["issue"]["status"] == "needs_review"
    mcp_server.leafgit_issue_submit_fix("REV-001", "def456", "Again")
    assert fake.calls == ["start REV-001"]  # only an open or blocked ticket is started

    called = client.post(
        "/api/mcp/call", json={"tool": "leafgit_issue_get", "arguments": {"issue_id": "REV-9"}}
    )
    assert (called.status_code, called.json()["detail"]) == (400, "No ticket REV-9")


def test_no_mcp_tool_approves_or_rejects() -> None:
    tools = {name for name in mcp_server.MCP_TOOL_FUNCTIONS if "issue" in name}
    assert tools == {
        "leafgit_issue_list",
        "leafgit_issue_get",
        "leafgit_issue_create",
        "leafgit_issue_submit_fix",
    }


def test_issues_tab_escapes_ticket_text() -> None:
    tab = PAGE[PAGE.index("// ── Revision Tickets") : PAGE.index("function openImageLightbox")]
    markup = "\n".join(line for line in tab.splitlines() if "showToast" not in line)
    for name in ("id", "status", "source", "target", "type", "commit", "guidance"):
        assert f"${{issue.{name}}}" not in markup
        assert f"${{i.{name}}}" not in markup
    assert "return escHtml(diff)" in tab
    for element in ("tabIssues", "tabBtnIssues", "btnTicketFromSelection"):
        assert f'id="{element}"' in PAGE


def test_mcp_cannot_write_ticket_files(config_dir: Path, sample_git_repo: Path) -> None:
    from leafgit import mcp_server
    from leafgit.registry import ProjectRegistry

    ProjectRegistry(config_dir).add_project("paper", sample_git_repo, "local_only")
    with pytest.raises(ValueError, match="leafgit_issue"):
        mcp_server.write_latex_file(".agents/issues/REV-001.md", "status: resolved", "paper")
