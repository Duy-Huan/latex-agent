"""Decoupled HTTP interface connecting LeafGit Tab 5 to an external Orca (stablyai/orca) box."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from leafgit.agent_sessions import AgentSessionStore
from leafgit.materials import MATERIALS_DIR_NAME
from leafgit.remote_bridge import process_remote_sync_event

AGENT_ALIASES: dict[str, str] = {
    "claude": "claude",
    "agy": "antigravity",
    "antigravity": "antigravity",
    "codex": "codex",
}

_CODEX_KEYWORDS = (
    "tikz",
    "pgfplot",
    "python",
    "script",
    "csv",
    "table",
    "ablation",
    "benchmark",
    "proof",
    "theorem",
    "equation",
    "code review",
)
_AGY_KEYWORDS = (
    "literature",
    "related work",
    "pdf",
    "notebooklm",
    "paperorchestra",
    "plot",
    "screenshot",
    "figure qa",
    "citation",
    "bibtex",
)


class OrcaPoolError(Exception):
    """Raised when the external Orca sidecar bridge is unconfigured, offline, or fails."""


class OrcaPoolConfig(BaseModel):
    """Persisted connection & worker state for the external ai-agents Orca box."""

    bridge_url: str = ""
    auth_token: str = ""
    enabled: bool = False
    default_worktree: str = "current"
    workers: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


ORCA_SIDECAR_SCRIPT = '''#!/usr/bin/env python3
"""Zero-dependency stdlib HTTP sidecar exposing local `orca-ide` CLI to LeafGit."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def resolve_orca_binary() -> str | None:
    env_cmd = os.environ.get("ORCA_CLI_COMMAND", "").strip()
    if env_cmd:
        return env_cmd
    if platform.system().lower() == "linux":
        # Never invoke bare `orca` on Linux (resolves to GNOME screen reader /usr/bin/orca)
        return shutil.which("orca-ide")
    return shutil.which("orca-ide") or shutil.which("orca")


def run_orca(args: list[str], cwd: str | None = None, timeout: int = 90) -> dict[str, Any]:
    binary = resolve_orca_binary()
    if not binary:
        return {"ok": False, "error": "orca-ide CLI not found in ai-agents box PATH."}
    proc = subprocess.run(
        [binary, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    out = proc.stdout.strip()
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or out or "orca command failed").strip()}
    try:
        return {"ok": True, "data": json.loads(out) if out else {}}
    except json.JSONDecodeError:
        return {"ok": True, "data": {"raw": out}}


def push_to_leafgit(leafgit_url: str, payload: dict[str, Any], token: str = "") -> None:
    if not leafgit_url:
        return
    req = urllib.request.Request(
        f"{leafgit_url.rstrip('/')}/api/remote-sync/event",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        urllib.request.urlopen(req, timeout=3)
    except Exception:
        pass


def make_handler(leafgit_url: str, auth_token: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _check_auth(self) -> bool:
            if not auth_token:
                return True
            hdr = self.headers.get("Authorization", "")
            if hdr != f"Bearer {auth_token}":
                self._send(401, {"detail": "Unauthorized"})
                return False
            return True

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            return json.loads(raw or "{}")

        def do_GET(self) -> None:
            if not self._check_auth():
                return
            if self.path == "/health":
                st = run_orca(["status", "--json"])
                wt = run_orca(["worktree", "list", "--json"])
                self._send(
                    200,
                    {
                        "online": st["ok"],
                        "binary": resolve_orca_binary(),
                        "status": st.get("data", {}),
                        "worktrees": wt.get("data", []),
                        "agents": ["claude", "antigravity", "codex"],
                        "error": st.get("error", ""),
                    },
                )
                return
            if self.path.startswith("/workers/") and self.path.endswith("/read"):
                dispatch_id = self.path.split("/")[2]
                res = run_orca(
                    ["orchestration", "worker-read", "--dispatch", dispatch_id, "--limit", "50"]
                )
                self._send(200 if res["ok"] else 502, res)
                return
            self._send(404, {"detail": "Not found"})

        def do_POST(self) -> None:
            if not self._check_auth():
                return
            body = self._read_json()
            if self.path == "/dispatch":
                objective = str(body.get("prompt", "")).strip()
                agent = str(body.get("agent", "claude")).strip()
                wt_mode = str(body.get("worktree_mode", "current")).strip()
                run_res = run_orca(
                    ["orchestration", "run-create", "--objective", objective[:120], "--json"]
                )
                run_id = str((run_res.get("data") or {}).get("runId") or "run_local")
                task_res = run_orca(
                    [
                        "orchestration",
                        "task-create",
                        "--spec",
                        objective,
                        "--task-title",
                        objective[:60],
                        "--json",
                    ]
                )
                task_id = str((task_res.get("data") or {}).get("taskId") or "task_local")
                cmd = [
                    "orchestration",
                    "worker-start",
                    "--task",
                    task_id,
                    "--worktree",
                    wt_mode,
                    "--agent",
                    agent,
                    "--keep-open",
                    "--json",
                ]
                if body.get("name"):
                    cmd.extend(["--name", str(body["name"])])
                if body.get("model"):
                    cmd.extend(["--model", str(body["model"])])
                if body.get("effort"):
                    cmd.extend(["--effort", str(body["effort"])])
                w_res = run_orca(cmd)
                if not w_res["ok"]:
                    self._send(502, w_res)
                    return
                data = w_res.get("data") or {}
                dispatch_id = str(data.get("dispatchId") or data.get("id") or f"disp_{task_id}")
                self._send(
                    200,
                    {
                        "run_id": run_id,
                        "task_id": task_id,
                        "dispatch_id": dispatch_id,
                        "agent": agent,
                        "worktree_mode": wt_mode,
                        "branch": str(data.get("branch") or ""),
                        "worktree_path": str(data.get("worktreePath") or ""),
                    },
                )
                return
            if self.path.startswith("/workers/") and self.path.endswith("/send"):
                dispatch_id = self.path.split("/")[2]
                cmd = [
                    "orchestration",
                    "send",
                    "--to",
                    f"dispatch:{dispatch_id}",
                    "--subject",
                    str(body.get("subject") or "Follow-up"),
                    "--body",
                    str(body.get("message") or ""),
                ]
                if body.get("interrupt"):
                    cmd.append("--interrupt")
                res = run_orca(cmd)
                self._send(200 if res["ok"] else 502, res)
                return
            self._send(404, {"detail": "Not found"})

        def do_DELETE(self) -> None:
            if not self._check_auth():
                return
            if self.path.startswith("/workers/"):
                dispatch_id = self.path.split("/")[2].split("?")[0]
                action = "worker-release" if "release=true" in self.path else "worker-stop"
                res = run_orca(["orchestration", action, "--dispatch", dispatch_id])
                self._send(200 if res["ok"] else 502, res)
                return
            self._send(404, {"detail": "Not found"})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="LeafGit <-> Orca HTTP Sidecar")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--leafgit-url", default=os.environ.get("LEAFGIT_URL", "http://leafgit:8765"))
    parser.add_argument("--token", default=os.environ.get("LEAFGIT_AUTH_TOKEN", ""))
    args = parser.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), make_handler(args.leafgit_url, args.token))
    print(f"LeafGit Orca Sidecar listening on http://{args.host}:{args.port} -> {args.leafgit_url}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
'''


def route_agent(prompt: str, preferred: str = "auto") -> tuple[str, str]:
    """Resolve target Orca agent (`claude`, `antigravity`, `codex`) and cleaned prompt."""
    clean = prompt.strip()
    mention = re.match(r"^@(claude|agy|antigravity|codex|auto)\b\s*", clean, re.I)
    chosen = preferred.strip().lower() or "auto"
    if mention:
        chosen = mention.group(1).lower()
        clean = clean[mention.end() :].strip() or clean

    if chosen in AGENT_ALIASES:
        return AGENT_ALIASES[chosen], clean

    low = clean.lower()
    if any(kw in low for kw in _CODEX_KEYWORDS):
        return "codex", clean
    if any(kw in low for kw in _AGY_KEYWORDS):
        return "antigravity", clean
    return "claude", clean


def export_sidecar_script(dest_path: Path) -> Path:
    """Write the standalone zero-dependency Orca sidecar script for the ai-agents box."""
    dest = dest_path.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(ORCA_SIDECAR_SCRIPT, encoding="utf-8")
    return dest


class OrcaPoolClient:
    """Decoupled HTTP interface to an external Orca runtime inside the ai-agents box."""

    def __init__(self, repo_path: Path, timeout: float = 5.0) -> None:
        self.repo_path = repo_path.resolve()
        self.timeout = timeout
        self.sessions_dir = self.repo_path / MATERIALS_DIR_NAME / "agent_sessions"
        self.config_path = self.sessions_dir / "orca_pool.json"

    def _load_config(self) -> OrcaPoolConfig:
        env_url = os.environ.get("LEAFGIT_ORCA_URL", "").strip()
        env_token = os.environ.get("LEAFGIT_ORCA_TOKEN", "").strip()
        if not self.config_path.is_file():
            return OrcaPoolConfig(bridge_url=env_url, auth_token=env_token)
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            cfg = OrcaPoolConfig(**raw)
        except (json.JSONDecodeError, ValueError):
            cfg = OrcaPoolConfig()
        if not cfg.bridge_url and env_url:
            cfg.bridge_url = env_url
        if not cfg.auth_token and env_token:
            cfg.auth_token = env_token
        return cfg

    def _save_config(self, cfg: OrcaPoolConfig) -> None:
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        cfg.updated_at = datetime.now(UTC).isoformat()
        self.config_path.write_text(json.dumps(cfg.model_dump(), indent=2) + "\n", encoding="utf-8")

    def _headers(self, cfg: OrcaPoolConfig) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if cfg.auth_token:
            headers["Authorization"] = f"Bearer {cfg.auth_token}"
        return headers

    def _require_url(self, cfg: OrcaPoolConfig) -> str:
        url = cfg.bridge_url.strip().rstrip("/")
        if not url:
            raise OrcaPoolError(
                "External Orca Bridge URL is not configured. Set it in Tab 5 (⚙ Orca Bridge) "
                "or run `lgit orca connect http://ai-agents:8766`."
            )
        return url

    def configure(
        self,
        bridge_url: str | None = None,
        auth_token: str | None = None,
        enabled: bool | None = None,
        default_worktree: str | None = None,
    ) -> dict[str, Any]:
        """Update Orca Pool connection settings and toggle state."""
        cfg = self._load_config()
        if bridge_url is not None:
            cfg.bridge_url = bridge_url.strip().rstrip("/")
        if auth_token is not None:
            cfg.auth_token = auth_token.strip()
        if enabled is not None:
            cfg.enabled = enabled
        if default_worktree is not None:
            if default_worktree not in {"current", "new-child"}:
                raise ValueError("default_worktree must be 'current' or 'new-child'.")
            cfg.default_worktree = default_worktree
        self._save_config(cfg)
        return self.status()

    def status(self) -> dict[str, Any]:
        """Check external Orca sidecar health and return persisted pool & worker state."""
        cfg = self._load_config()
        online = False
        remote_agents = ["claude", "antigravity", "codex"]
        remote_error = ""
        if cfg.bridge_url:
            try:
                resp = httpx.get(
                    f"{cfg.bridge_url.rstrip('/')}/health",
                    headers=self._headers(cfg),
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    online = bool(data.get("online", True))
                    if isinstance(data.get("agents"), list):
                        remote_agents = [str(a) for a in data["agents"]]
                    remote_error = str(data.get("error") or "")
                else:
                    remote_error = f"HTTP {resp.status_code}"
            except Exception as exc:
                remote_error = str(exc)

        return {
            "configured": bool(cfg.bridge_url),
            "bridge_url": cfg.bridge_url,
            "enabled": cfg.enabled,
            "default_worktree": cfg.default_worktree,
            "online": online,
            "agents": remote_agents,
            "workers": list(reversed(cfg.workers[-30:])),
            "error": remote_error,
        }

    def dispatch(
        self,
        prompt: str,
        agent: str = "auto",
        worktree_mode: str | None = None,
        model: str | None = None,
        effort: str | None = None,
        session_store: AgentSessionStore | None = None,
        project: str | None = None,
    ) -> dict[str, Any]:
        """Dispatch a prompt to an Orca worker (claude / antigravity / codex) via HTTP sidecar."""
        clean_prompt = prompt.strip()
        if not clean_prompt:
            raise ValueError("Prompt cannot be empty.")
        cfg = self._load_config()
        base_url = self._require_url(cfg)
        resolved_agent, routed_prompt = route_agent(clean_prompt, preferred=agent)
        wt_mode = worktree_mode or cfg.default_worktree or "current"
        if wt_mode not in {"current", "new-child"}:
            raise ValueError("worktree_mode must be 'current' or 'new-child'.")

        payload: dict[str, Any] = {
            "prompt": routed_prompt,
            "agent": resolved_agent,
            "worktree_mode": wt_mode,
        }
        if model:
            payload["model"] = model
        if effort:
            payload["effort"] = effort

        try:
            resp = httpx.post(
                f"{base_url}/dispatch",
                json=payload,
                headers=self._headers(cfg),
                timeout=max(self.timeout, 15.0),
            )
            if resp.status_code >= 400:
                raise OrcaPoolError(f"Orca dispatch failed ({resp.status_code}): {resp.text}")
            data = resp.json()
        except OrcaPoolError:
            raise
        except Exception as exc:
            raise OrcaPoolError(f"Cannot reach Orca sidecar at {base_url}: {exc}") from exc

        dispatch_id = str(data.get("dispatch_id") or "")
        provider_alias = "agy" if resolved_agent == "antigravity" else resolved_agent
        worker = {
            "dispatch_id": dispatch_id,
            "run_id": str(data.get("run_id") or ""),
            "task_id": str(data.get("task_id") or ""),
            "agent": resolved_agent,
            "provider": provider_alias,
            "worktree_mode": wt_mode,
            "branch": str(data.get("branch") or ""),
            "worktree_path": str(data.get("worktree_path") or ""),
            "prompt": routed_prompt[:240],
            "status": "running",
            "created_at": datetime.now(UTC).isoformat(),
        }

        if session_store is not None and project:
            sync_res = process_remote_sync_event(
                payload={
                    "provider": provider_alias,
                    "native_session_id": f"orca:{dispatch_id}",
                    "session_title": f"[Orca {provider_alias}] {routed_prompt[:48]}",
                    "user_message": routed_prompt,
                    "model_name": model or f"orca/{resolved_agent}",
                    "orca_dispatch_id": dispatch_id,
                    "worktree_branch": worker["branch"],
                },
                session_store=session_store,
                repo_path=self.repo_path,
                project=project,
            )
            worker["session_id"] = sync_res["session_id"]

        cfg.workers.append(worker)
        self._save_config(cfg)
        return worker

    def dispatch_fleet(
        self,
        objective: str,
        subtasks: list[dict[str, str]],
        session_store: AgentSessionStore | None = None,
        project: str | None = None,
    ) -> dict[str, Any]:
        """Fan out parallel specialist workers across isolated new-child Git worktrees."""
        if not subtasks:
            raise ValueError("subtasks cannot be empty.")
        dispatched: list[dict[str, Any]] = []
        for item in subtasks:
            task_prompt = str(item.get("prompt") or "").strip()
            task_agent = str(item.get("agent") or "auto").strip()
            if not task_prompt:
                continue
            worker = self.dispatch(
                prompt=f"[{objective.strip()}] {task_prompt}" if objective.strip() else task_prompt,
                agent=task_agent,
                worktree_mode="new-child",
                session_store=session_store,
                project=project,
            )
            dispatched.append(worker)
        return {"objective": objective, "workers": dispatched, "count": len(dispatched)}

    def send_followup(
        self,
        dispatch_id: str,
        message: str,
        interrupt: bool = False,
    ) -> dict[str, Any]:
        """Send a follow-up instruction to an active or finished --keep-open Orca worker."""
        clean_msg = message.strip()
        if not clean_msg:
            raise ValueError("Follow-up message cannot be empty.")
        cfg = self._load_config()
        base_url = self._require_url(cfg)
        try:
            resp = httpx.post(
                f"{base_url}/workers/{dispatch_id}/send",
                json={"message": clean_msg, "interrupt": interrupt},
                headers=self._headers(cfg),
                timeout=max(self.timeout, 15.0),
            )
            if resp.status_code >= 400:
                raise OrcaPoolError(f"Orca send failed ({resp.status_code}): {resp.text}")
            return {"dispatch_id": dispatch_id, "sent": True, "response": resp.json()}
        except OrcaPoolError:
            raise
        except Exception as exc:
            raise OrcaPoolError(f"Cannot reach Orca sidecar at {base_url}: {exc}") from exc

    def sync_worker(
        self,
        dispatch_id: str,
        session_store: AgentSessionStore,
        project: str,
    ) -> dict[str, Any]:
        """Read latest output from an Orca worker and sync it into Tab 5 unified remote timeline."""
        cfg = self._load_config()
        base_url = self._require_url(cfg)
        try:
            resp = httpx.get(
                f"{base_url}/workers/{dispatch_id}/read",
                headers=self._headers(cfg),
                timeout=max(self.timeout, 15.0),
            )
            if resp.status_code >= 400:
                raise OrcaPoolError(f"Orca read failed ({resp.status_code}): {resp.text}")
            raw_data = resp.json().get("data", {})
        except OrcaPoolError:
            raise
        except Exception as exc:
            raise OrcaPoolError(f"Cannot reach Orca sidecar at {base_url}: {exc}") from exc

        text_out = (
            str(raw_data.get("output") or raw_data.get("raw") or json.dumps(raw_data))
            if isinstance(raw_data, dict)
            else str(raw_data)
        ).strip()
        worker = next((w for w in cfg.workers if w.get("dispatch_id") == dispatch_id), None)
        provider = str(worker.get("provider", "claude")) if worker else "claude"

        sync_res = process_remote_sync_event(
            payload={
                "provider": provider,
                "native_session_id": f"orca:{dispatch_id}",
                "assistant_message": text_out[:4000],
                "orca_dispatch_id": dispatch_id,
            },
            session_store=session_store,
            repo_path=self.repo_path,
            project=project,
        )
        return {"dispatch_id": dispatch_id, "synced": True, "session": sync_res}

    def stop_worker(self, dispatch_id: str, release: bool = False) -> dict[str, Any]:
        """Stop or release an Orca worker on the external ai-agents box."""
        cfg = self._load_config()
        base_url = self._require_url(cfg)
        try:
            resp = httpx.delete(
                f"{base_url}/workers/{dispatch_id}",
                params={"release": "true" if release else "false"},
                headers=self._headers(cfg),
                timeout=max(self.timeout, 15.0),
            )
            if resp.status_code >= 400:
                raise OrcaPoolError(f"Orca stop failed ({resp.status_code}): {resp.text}")
        except OrcaPoolError:
            raise
        except Exception as exc:
            raise OrcaPoolError(f"Cannot reach Orca sidecar at {base_url}: {exc}") from exc

        for w in cfg.workers:
            if w.get("dispatch_id") == dispatch_id:
                w["status"] = "released" if release else "stopped"
        self._save_config(cfg)
        return {"dispatch_id": dispatch_id, "status": "released" if release else "stopped"}
