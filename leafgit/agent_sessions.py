"""SQLite + per-repo .paper_materials JSONL store for AI Agent sessions and tool actions."""

from __future__ import annotations

import contextvars
import json
import os
import socket
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from leafgit.registry import get_default_config_dir

current_agent_source: contextvars.ContextVar[str] = contextvars.ContextVar(
    "leafgit_agent_source", default="stdio"
)


def get_device_id() -> str:
    """Return human-readable device identifier (e.g. 'home-pc' or 'laptop')."""
    env_name = os.environ.get("LEAFGIT_DEVICE_NAME", "").strip()
    raw = env_name or socket.gethostname() or "local"
    cleaned = "".join(c if c.isalnum() or c in "-_" else "-" for c in raw).strip("-")
    return cleaned[:32] or "local"


class AgentSession(BaseModel):
    """Structured record of an AI Agent working session on a paper."""

    id: int
    session_uid: str = ""
    device_id: str = ""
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
                    session_uid TEXT NOT NULL DEFAULT '',
                    device_id TEXT NOT NULL DEFAULT '',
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
            for col_name, col_def in (
                ("model_name", "TEXT"),
                ("session_uid", "TEXT NOT NULL DEFAULT ''"),
                ("device_id", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col_name not in cols:  # pragma: no cover
                    conn.execute(f"ALTER TABLE agent_sessions ADD COLUMN {col_name} {col_def}")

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
        device_id: str | None = None,
        session_uid: str | None = None,
    ) -> AgentSession:
        """Record an AI session summary, link recent unlinked actions, and mirror to repo."""
        now = datetime.now(UTC).isoformat()
        uid = session_uid or uuid.uuid4().hex
        dev = device_id or get_device_id()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_sessions
                (session_uid, device_id, project, agent_name, model_name, session_title,
                 user_intent, agent_response_summary, commit_sha, remote_url, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    dev,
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
            session_uid=uid,
            device_id=dev,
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
            self.export_session_record(session_id, repo_path)
            if remote_url:
                save_active_remote(
                    repo_path=repo_path,
                    provider=agent_name,
                    url=remote_url,
                    device_id=dev,
                    model_name=model_name,
                    session_uid=uid,
                )

        return session

    def export_session_record(self, session_id: int, repo_path: Path) -> Path | None:
        """Write a zero-conflict per-session JSON snapshot into .paper_materials/agent_sessions/."""
        detail = self.get_session_detail(session_id)
        if detail is None:
            return None
        sess = detail["session"]
        uid = str(sess.get("session_uid") or f"id{session_id}")
        dev = str(sess.get("device_id") or "local")
        ts = str(sess.get("created_at") or "").replace(":", "").replace("-", "")[:15] or "00000000"
        records_dir = repo_path.resolve() / ".paper_materials" / "agent_sessions" / "records"
        records_dir.mkdir(parents=True, exist_ok=True)
        target = records_dir / f"{ts}_{dev}_{uid[:8]}.json"
        target.write_text(json.dumps(detail, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return target

    def hydrate_from_repo(self, repo_path: Path, project: str) -> dict[str, int]:
        """Import/upsert per-session records from .paper_materials/agent_sessions/ into SQLite."""
        records_dir = repo_path.resolve() / ".paper_materials" / "agent_sessions" / "records"
        imported = 0
        updated = 0
        if not records_dir.is_dir():
            return {"imported": 0, "updated": 0}

        for rec_file in sorted(records_dir.glob("*.json")):
            try:
                payload = json.loads(rec_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            sess = payload.get("session")
            if not isinstance(sess, dict):
                continue
            uid = str(sess.get("session_uid") or rec_file.stem)
            messages = payload.get("messages") or []
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT id FROM agent_sessions WHERE session_uid = ?", (uid,)
                ).fetchone()
                if existing is None:
                    cur = conn.execute(
                        """
                        INSERT INTO agent_sessions
                        (session_uid, device_id, project, agent_name, model_name, session_title,
                         user_intent, agent_response_summary, commit_sha, remote_url,
                         status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            uid,
                            str(sess.get("device_id") or "remote"),
                            project,
                            str(sess.get("agent_name") or "claude"),
                            sess.get("model_name"),
                            str(sess.get("session_title") or "Synced Session"),
                            str(sess.get("user_intent") or ""),
                            str(sess.get("agent_response_summary") or ""),
                            sess.get("commit_sha"),
                            sess.get("remote_url"),
                            str(sess.get("status") or "completed"),
                            str(sess.get("created_at") or datetime.now(UTC).isoformat()),
                        ),
                    )
                    sid = int(cur.lastrowid or 0)
                    imported += 1
                else:
                    sid = int(existing["id"])
                    conn.execute(
                        """
                        UPDATE agent_sessions
                        SET remote_url = COALESCE(?, remote_url),
                            commit_sha = COALESCE(?, commit_sha),
                            model_name = COALESCE(?, model_name)
                        WHERE id = ?
                        """,
                        (
                            sess.get("remote_url"),
                            sess.get("commit_sha"),
                            sess.get("model_name"),
                            sid,
                        ),
                    )
                    updated += 1

                existing_msg_keys = {
                    (str(r["role"]), str(r["created_at"]), str(r["content"]))
                    for r in conn.execute(
                        "SELECT role, created_at, content FROM agent_messages WHERE session_id = ?",
                        (sid,),
                    ).fetchall()
                }
                for m in messages:
                    m_role = str(m.get("role") or "user")
                    m_ts = str(m.get("created_at") or "")
                    m_content = str(m.get("content") or "")
                    if (m_role, m_ts, m_content) not in existing_msg_keys:
                        conn.execute(
                            """
                            INSERT INTO agent_messages
                            (session_id, role, content, attachments_json, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                sid,
                                m_role,
                                m_content,
                                json.dumps(m.get("attachments") or [], default=str),
                                m_ts or datetime.now(UTC).isoformat(),
                            ),
                        )
        return {"imported": imported, "updated": updated}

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
        repo_path: Path | None = None,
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
        msg = AgentMessage(
            id=msg_id,
            session_id=session_id,
            role=role,
            content=content,
            attachments=att_list,
            created_at=now,
        )
        if repo_path is not None:
            self.export_session_record(session_id, repo_path)
        return msg

    def update_remote_url(
        self, session_id: int, remote_url: str, repo_path: Path | None = None
    ) -> AgentSession | None:
        """Link or update a Claude Web / Antigravity Web remote-control URL on a session."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE agent_sessions SET remote_url = ? WHERE id = ?",
                (remote_url, session_id),
            )
            row = conn.execute(
                "SELECT * FROM agent_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        session = AgentSession(**dict(row))
        if repo_path is not None:
            self.export_session_record(session_id, repo_path)
            save_active_remote(
                repo_path=repo_path,
                provider=session.agent_name,
                url=remote_url,
                device_id=session.device_id or get_device_id(),
                model_name=session.model_name,
                session_uid=session.session_uid,
            )
        return session

    def build_handoff_context(self, session_id: int) -> str | None:
        """Build a concise cross-device handoff prompt to resume a session on another machine."""
        detail = self.get_session_detail(session_id)
        if detail is None:
            return None
        s = detail["session"]
        msgs = detail["messages"][-6:]
        lines = [
            f"# LeafGit Session Handoff — {s['session_title']}",
            f"- Project: `{s['project']}` | Agent: `{s['agent_name']}`"
            + (f" ({s['model_name']})" if s.get("model_name") else ""),
            f"- Origin Device: `{s.get('device_id') or 'local'}` | UID: `{s.get('session_uid')}`",
        ]
        if s.get("commit_sha"):
            lines.append(f"- Last Commit: `{s['commit_sha']}`")
        if s.get("remote_url"):
            lines.append(f"- Remote Control URL: {s['remote_url']}")
        if s.get("user_intent"):
            lines.append(f"\n## Initial Goal\n{s['user_intent']}")
        if s.get("agent_response_summary"):
            lines.append(f"\n## Progress Summary\n{s['agent_response_summary']}")
        if msgs:
            lines.append("\n## Recent Conversation Turns")
            for m in msgs:
                att_str = " ".join(
                    f"@{a['rel_path']}" for a in (m.get("attachments") or []) if a.get("rel_path")
                )
                suffix = f" [Attachments: {att_str}]" if att_str else ""
                lines.append(f"- **{m['role']}**: {m['content']}{suffix}")
        lines.append("\nPlease continue seamlessly from this state without repeating prior work.")
        return "\n".join(lines)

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


def save_active_remote(
    repo_path: Path,
    provider: str,
    url: str,
    device_id: str | None = None,
    model_name: str | None = None,
    session_uid: str | None = None,
) -> dict[str, Any]:
    """Persist latest live /remote-control URL into .paper_materials/agent_sessions/."""
    sessions_dir = repo_path.resolve() / ".paper_materials" / "agent_sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    path = sessions_dir / "active_remotes.json"
    remotes = load_active_remotes(repo_path)
    entry = {
        "provider": provider,
        "url": url,
        "device_id": device_id or get_device_id(),
        "model_name": model_name,
        "session_uid": session_uid,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    remotes[provider] = entry
    path.write_text(json.dumps(remotes, indent=2) + "\n", encoding="utf-8")
    return entry


def load_active_remotes(repo_path: Path) -> dict[str, dict[str, Any]]:
    """Load active /remote-control URLs published by Home PC or other devices."""
    path = repo_path.resolve() / ".paper_materials" / "agent_sessions" / "active_remotes.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}
