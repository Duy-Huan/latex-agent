"""SQLite + per-repo .paper_materials JSONL store for AI Agent sessions and tool actions."""

from __future__ import annotations

import contextvars
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from leafgit.registry import get_default_config_dir

current_agent_source: contextvars.ContextVar[str] = contextvars.ContextVar(
    "leafgit_agent_source", default="stdio"
)


MODEL_POOL: list[dict[str, str]] = [
    {
        "id": "claude-opus-4-6",
        "label": "Claude Opus 4.6",
        "provider": "claude",
        "cli": "claude",
        "tier": "Deep Reasoning",
        "best_for": "Paper architecture, methodology proofs & complex revisions",
    },
    {
        "id": "claude-sonnet-4-6",
        "label": "Claude Sonnet 4.6",
        "provider": "claude",
        "cli": "claude",
        "tier": "Balanced",
        "best_for": "Daily LaTeX drafting, TikZ diagrams & section polishing",
    },
    {
        "id": "claude-haiku-4-5",
        "label": "Claude Haiku 4.5",
        "provider": "claude",
        "cli": "claude",
        "tier": "Fast",
        "best_for": "Quick grammar fixes, BibTeX checks & formatting",
    },
    {
        "id": "gemini-2.5-pro",
        "label": "Gemini 2.5 Pro",
        "provider": "agy",
        "cli": "agy",
        "tier": "Long Context",
        "best_for": "Full-PDF reading, Related Work synthesis & multi-doc analysis",
    },
    {
        "id": "gemini-2.5-flash",
        "label": "Gemini 2.5 Flash",
        "provider": "agy",
        "cli": "agy",
        "tier": "Fast Multimodal",
        "best_for": "Rapid plot/image inspection & iterative TikZ layout",
    },
    {
        "id": "antigravity-agent",
        "label": "Antigravity Agent",
        "provider": "agy",
        "cli": "agy",
        "tier": "Agentic",
        "best_for": "Autonomous PaperOrchestra pipeline & end-to-end builds",
    },
    {
        "id": "gpt-5-codex",
        "label": "GPT-5 Codex",
        "provider": "codex",
        "cli": "codex",
        "tier": "Code & LaTeX",
        "best_for": "TikZ code generation, experiment scripts & CSV/table pipelines",
    },
    {
        "id": "o3",
        "label": "OpenAI o3",
        "provider": "codex",
        "cli": "codex",
        "tier": "Math & Logic",
        "best_for": "Formal theorems, derivations & ablation verification",
    },
    {
        "id": "gpt-4.1",
        "label": "GPT-4.1",
        "provider": "codex",
        "cli": "codex",
        "tier": "Fast",
        "best_for": "Structured LaTeX refactoring & BibTeX cleanup",
    },
]


class AgentSession(BaseModel):
    """Structured record of an AI Agent working session on a paper."""

    id: int
    project: str
    agent_name: str
    model_name: str | None = None
    session_title: str
    user_intent: str
    agent_response_summary: str
    commit_sha: str | None = None
    remote_url: str | None = None
    status: str = "completed"
    created_at: str


class AgentToolAction(BaseModel):
    """Single audited MCP tool invocation by an AI Agent."""

    id: int
    session_id: int | None = None
    project: str | None = None
    agent_source: str
    tool_name: str
    arguments_json: str
    result_summary: str
    success: bool
    duration_ms: int
    created_at: str


class AgentMessage(BaseModel):
    """Single multimodal chat turn (text + attached files/images) inside an AI session."""

    id: int
    session_id: int
    role: str
    content: str
    attachments: list[dict[str, Any]] = []
    created_at: str


class AgentSessionStore:
    """SQLite (WAL) store for AI Agent chat sessions and tool action timelines."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = config_dir if config_dir is not None else get_default_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.config_dir / "agent_sessions.db"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    model_name TEXT,
                    session_title TEXT NOT NULL,
                    user_intent TEXT NOT NULL,
                    agent_response_summary TEXT NOT NULL,
                    commit_sha TEXT,
                    remote_url TEXT,
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_tool_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER,
                    project TEXT,
                    agent_source TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    result_summary TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES agent_sessions(id)
                );
                CREATE TABLE IF NOT EXISTS agent_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES agent_sessions(id)
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(agent_sessions)").fetchall()}
            if "model_name" not in cols:  # pragma: no cover
                conn.execute("ALTER TABLE agent_sessions ADD COLUMN model_name TEXT")

    def record_tool_action(
        self,
        project: str | None,
        agent_source: str,
        tool_name: str,
        arguments: dict[str, Any],
        result_summary: str,
        success: bool = True,
        duration_ms: int = 0,
        session_id: int | None = None,
    ) -> AgentToolAction:
        """Persist a single MCP tool execution with agent attribution."""
        now = datetime.now(UTC).isoformat()
        args_json = json.dumps(arguments, default=str)[:2000]
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_tool_actions
                (session_id, project, agent_source, tool_name, arguments_json,
                 result_summary, success, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    project,
                    agent_source,
                    tool_name,
                    args_json,
                    result_summary[:1000],
                    1 if success else 0,
                    duration_ms,
                    now,
                ),
            )
            action_id = int(cur.lastrowid or 0)
        return AgentToolAction(
            id=action_id,
            session_id=session_id,
            project=project,
            agent_source=agent_source,
            tool_name=tool_name,
            arguments_json=args_json,
            result_summary=result_summary[:1000],
            success=success,
            duration_ms=duration_ms,
            created_at=now,
        )

    def log_session(
        self,
        project: str,
        agent_name: str,
        session_title: str,
        user_intent: str,
        agent_response_summary: str,
        commit_sha: str | None = None,
        remote_url: str | None = None,
        status: str = "completed",
        repo_path: Path | None = None,
        model_name: str | None = None,
    ) -> AgentSession:
        """Record an AI session summary, link recent unlinked actions, and mirror to repo JSONL."""
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_sessions
                (project, agent_name, model_name, session_title, user_intent,
                 agent_response_summary, commit_sha, remote_url, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project,
                    agent_name,
                    model_name,
                    session_title,
                    user_intent,
                    agent_response_summary,
                    commit_sha,
                    remote_url,
                    status,
                    now,
                ),
            )
            session_id = int(cur.lastrowid or 0)
            # Attach recent unlinked actions from the same agent & project
            conn.execute(
                """
                UPDATE agent_tool_actions
                SET session_id = ?
                WHERE session_id IS NULL
                  AND agent_source = ?
                  AND (project = ? OR project IS NULL)
                """,
                (session_id, agent_name, project),
            )

        session = AgentSession(
            id=session_id,
            project=project,
            agent_name=agent_name,
            model_name=model_name,
            session_title=session_title,
            user_intent=user_intent,
            agent_response_summary=agent_response_summary,
            commit_sha=commit_sha,
            remote_url=remote_url,
            status=status,
            created_at=now,
        )

        if repo_path is not None:
            sessions_dir = repo_path.resolve() / ".paper_materials" / "agent_sessions"
            sessions_dir.mkdir(parents=True, exist_ok=True)
            with (sessions_dir / "sessions.jsonl").open("a", encoding="utf-8") as fp:
                fp.write(session.model_dump_json() + "\n")

        return session

    def list_sessions(
        self,
        project: str | None = None,
        agent_name: str | None = None,
        date: str | None = None,
        has_commit: bool | None = None,
        limit: int = 50,
    ) -> list[AgentSession]:
        """Query recorded AI sessions with optional project, agent, date, and commit filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if project:
            clauses.append("project = ?")
            params.append(project)
        if agent_name:
            clauses.append("agent_name = ?")
            params.append(agent_name)
        if date:
            clauses.append("created_at LIKE ?")
            params.append(f"{date}%")
        if has_commit is True:
            clauses.append("commit_sha IS NOT NULL AND commit_sha != ''")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_sessions {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [AgentSession(**dict(r)) for r in rows]

    def add_message(
        self,
        session_id: int,
        role: str,
        content: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> AgentMessage:
        """Append a multimodal message (text + file/image attachments) to a session."""
        now = datetime.now(UTC).isoformat()
        att_list = attachments or []
        att_json = json.dumps(att_list, default=str)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_messages (session_id, role, content, attachments_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, content, att_json, now),
            )
            msg_id = int(cur.lastrowid or 0)
        return AgentMessage(
            id=msg_id,
            session_id=session_id,
            role=role,
            content=content,
            attachments=att_list,
            created_at=now,
        )

    def update_remote_url(self, session_id: int, remote_url: str) -> AgentSession | None:
        """Link or update a Claude Web / Antigravity Web remote-control URL on a session."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE agent_sessions SET remote_url = ? WHERE id = ?",
                (remote_url, session_id),
            )
            row = conn.execute(
                "SELECT * FROM agent_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return AgentSession(**dict(row)) if row is not None else None

    def get_session_detail(self, session_id: int) -> dict[str, Any] | None:
        """Return a session, its multimodal messages, and all linked MCP tool actions."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM agent_sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return None
            action_rows = conn.execute(
                "SELECT * FROM agent_tool_actions WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
            msg_rows = conn.execute(
                "SELECT * FROM agent_messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        session = AgentSession(**dict(row))
        actions = [
            AgentToolAction(**{**dict(a), "success": bool(a["success"])}).model_dump()
            for a in action_rows
        ]
        messages = [
            AgentMessage(
                id=int(m["id"]),
                session_id=int(m["session_id"]),
                role=str(m["role"]),
                content=str(m["content"]),
                attachments=json.loads(m["attachments_json"] or "[]"),
                created_at=str(m["created_at"]),
            ).model_dump()
            for m in msg_rows
        ]
        return {"session": session.model_dump(), "actions": actions, "messages": messages}

    def list_actions(
        self,
        project: str | None = None,
        agent_source: str | None = None,
        limit: int = 50,
    ) -> list[AgentToolAction]:
        """List recent MCP tool executions across agents."""
        clauses: list[str] = []
        params: list[Any] = []
        if project:
            clauses.append("project = ?")
            params.append(project)
        if agent_source:
            clauses.append("agent_source = ?")
            params.append(agent_source)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_tool_actions {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [AgentToolAction(**{**dict(r), "success": bool(r["success"])}) for r in rows]
