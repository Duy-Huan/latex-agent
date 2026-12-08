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
from leafgit.fsutil import atomic_write_text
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
import hmac
import json
import os
import platform
import re
import shutil
import subprocess
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

_DISPATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_VALID_AGENTS = {"claude", "antigravity", "codex"}
_VALID_WT_MODES = {"current", "new-child"}
_MAX_BODY_BYTES = 1_048_576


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
    try:
        proc = subprocess.run(
            [binary, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"orca command timed out after {timeout}s."}
    except OSError as exc:
        return {"ok": False, "error": f"failed to run orca binary: {exc}"}
    out = proc.stdout.strip()
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or out or "orca command failed").strip()}
    try:
        data = json.loads(out) if out else {}
    except json.JSONDecodeError:
        return {"ok": True, "data": {"raw": out}}
    if isinstance(data, dict) and "ok" in data:  # --json wraps answers: {"ok", "result"}
        if not data["ok"]:
            return {"ok": False, "error": json.dumps(data.get("error") or data)}
        data = data.get("result", {})
    return {"ok": True, "data": data}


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
        with urllib.request.urlopen(req, timeout=3):
            pass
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
            if not hmac.compare_digest(hdr, f"Bearer {auth_token}"):
                self._send(401, {"detail": "Unauthorized"})
                return False
            return True

        def _read_json(self) -> dict[str, Any] | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, {"detail": "Invalid Content-Length"})
                return None
            if length < 0 or length > _MAX_BODY_BYTES:
                self._send(413, {"detail": "Request body too large"})
                return None
            raw = self.rfile.read(length).decode("utf-8", errors="replace") if length else "{}"
            try:
                parsed = json.loads(raw or "{}")
            except json.JSONDecodeError:
                self._send(400, {"detail": "Invalid JSON body"})
                return None
            if not isinstance(parsed, dict):
                self._send(400, {"detail": "JSON body must be an object"})
                return None
            return parsed

        def _valid_dispatch_id(self, raw_id: str) -> str | None:
            if not _DISPATCH_ID_RE.match(raw_id):
                self._send(400, {"detail": "Invalid dispatch_id"})
                return None
            return raw_id

        def do_GET(self) -> None:
            if not self._check_auth():
                return
            if self.path == "/health":
                st = run_orca(["status", "--json"])
                wt = run_orca(["worktree", "list", "--json"]).get("data", [])
                if isinstance(wt, dict):
                    wt = wt.get("worktrees", [])
                self._send(
                    200,
                    {
                        "online": st["ok"],
                        "binary": resolve_orca_binary(),
                        "status": st.get("data", {}),
                        "worktrees": wt,
                        "agents": ["claude", "antigravity", "codex"],
                        "error": st.get("error", ""),
                    },
                )
                return
            if self.path.startswith("/workers/") and self.path.endswith("/read"):
                parts = self.path.split("/")
                if len(parts) != 4:
                    self._send(404, {"detail": "Not found"})
                    return
                dispatch_id = self._valid_dispatch_id(parts[2])
                if not dispatch_id:
                    return
                res = run_orca(
                    [
                        "orchestration",
                        "worker-read",
                        "--dispatch",
                        dispatch_id,
                        "--limit",
                        "50",
                        "--json",
                    ]
                )
                self._send(200 if res["ok"] else 502, res)
                return
            self._send(404, {"detail": "Not found"})

        def do_POST(self) -> None:
            if not self._check_auth():
                return
            body = self._read_json()
            if body is None:
                return
            if self.path == "/dispatch":
                objective = str(body.get("prompt", "")).strip()
                agent = str(body.get("agent", "claude")).strip()
                wt_mode = str(body.get("worktree_mode", "current")).strip()
                if not objective:
                    self._send(400, {"detail": "prompt cannot be empty"})
                    return
                if agent not in _VALID_AGENTS or wt_mode not in _VALID_WT_MODES:
                    self._send(400, {"detail": "Invalid agent or worktree_mode"})
                    return
                run_res = run_orca(
                    ["orchestration", "run-create", f"--objective={objective[:120]}", "--json"]
                )
                run_id = str((run_res.get("data") or {}).get("runId") or "run_local")
                task_res = run_orca(
                    [
                        "orchestration",
                        "task-create",
                        f"--spec={objective}",
                        f"--task-title={objective[:60]}",
                        "--json",
                    ]
                )
                if not task_res["ok"]:
                    self._send(502, task_res)
                    return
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
                for opt in ("name", "model", "effort"):
                    val = str(body.get(opt) or "").strip()
                    if val and not val.startswith("-"):
                        cmd.extend([f"--{opt}", val])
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
                parts = self.path.split("/")
                if len(parts) != 4:
                    self._send(404, {"detail": "Not found"})
                    return
                dispatch_id = self._valid_dispatch_id(parts[2])
                if not dispatch_id:
                    return
                cmd = [
                    "orchestration",
                    "send",
                    "--to",
                    f"dispatch:{dispatch_id}",
                    f"--subject={str(body.get('subject') or 'Follow-up')}",
                    f"--body={str(body.get('message') or '')}",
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
                raw_path, _, query = self.path.partition("?")
                parts = raw_path.split("/")
                if len(parts) != 3:
                    self._send(404, {"detail": "Not found"})
                    return
                dispatch_id = self._valid_dispatch_id(parts[2])
                if not dispatch_id:
                    return
                action = "worker-release" if "release=true" in query else "worker-stop"
                res = run_orca(["orchestration", action, "--dispatch", dispatch_id])
                self._send(200 if res["ok"] else 502, res)
                return
            self._send(404, {"detail": "Not found"})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="LeafGit <-> Orca HTTP Sidecar")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--leafgit-url", default=os.environ.get("LEAFGIT_URL", "http://127.0.0.1:8765"))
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


_DISPATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _worker_text(data: dict[str, Any]) -> str:
    """The worker's latest answer from `worker-read --json`, not the whole transcript."""
    transcript = data.get("transcript")
    messages = transcript.get("messages", []) if isinstance(transcript, dict) else []
    for message in reversed(messages):
        if message.get("role") != "assistant":
            continue
        parts = [b.get("text", "") for b in message.get("blocks", []) if b.get("type") == "text"]
        if text := "\n".join(p for p in parts if p).strip():
            return text
    return str(data.get("output") or data.get("raw") or json.dumps(data))


def _validate_dispatch_id(dispatch_id: str) -> str:
    clean = dispatch_id.strip()
    if not _DISPATCH_ID_RE.match(clean):
        raise ValueError(f"Invalid dispatch_id: {dispatch_id!r}")
    return clean


def export_sidecar_script(dest_path: Path) -> Path:
    """Write the standalone zero-dependency Orca sidecar script for the ai-agents box."""
    dest = dest_path.resolve()
    atomic_write_text(dest, ORCA_SIDECAR_SCRIPT)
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
            cfg = OrcaPoolConfig(**raw) if isinstance(raw, dict) else OrcaPoolConfig()
        except (json.JSONDecodeError, ValueError, TypeError, OSError):
            cfg = OrcaPoolConfig()
        if not cfg.bridge_url and env_url:
            cfg.bridge_url = env_url
        if not cfg.auth_token and env_token:
            cfg.auth_token = env_token
        return cfg

    def _save_config(self, cfg: OrcaPoolConfig) -> None:
        cfg.updated_at = datetime.now(UTC).isoformat()
        self._ignore_config_in_git()
        atomic_write_text(
            self.config_path, json.dumps(cfg.model_dump(), indent=2) + "\n", mode=0o600
        )

    def _ignore_config_in_git(self) -> None:
        ignore = self.sessions_dir / ".gitignore"
        existing = ignore.read_text(encoding="utf-8") if ignore.is_file() else ""
        if self.config_path.name not in existing.splitlines():
            separator = "\n" if existing and not existing.endswith("\n") else ""
            atomic_write_text(ignore, f"{existing}{separator}{self.config_path.name}\n")

    def _headers(self, cfg: OrcaPoolConfig) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if cfg.auth_token:
            headers["Authorization"] = f"Bearer {cfg.auth_token}"
        return headers

    def _require_url(self, cfg: OrcaPoolConfig) -> str:
        url = cfg.bridge_url.strip().rstrip("/")
        if not url:
            raise OrcaPoolError(
                "External Orca Bridge URL is not configured. Set it in the Sessions tab "
                "(⚙ Orca Bridge) "
                "or run `lgit orca connect http://ai-agents:8766`."
            )
        return url

    def _sidecar_request(
        self,
        method: str,
        path: str,
        cfg: OrcaPoolConfig,
        action: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        expect_json: bool = True,
    ) -> Any:
        base_url = self._require_url(cfg)
        url = f"{base_url}{path}"
        headers = self._headers(cfg)
        timeout = max(self.timeout, 15.0)
        try:
            if method == "POST":
                resp = httpx.post(url, json=json_body, headers=headers, timeout=timeout)
            elif method == "DELETE":
                resp = httpx.delete(url, params=params, headers=headers, timeout=timeout)
            else:
                resp = httpx.get(url, headers=headers, timeout=timeout)
            if resp.status_code >= 400:
                raise OrcaPoolError(f"Orca {action} failed ({resp.status_code}): {resp.text}")
            return resp.json() if expect_json else None
        except OrcaPoolError:
            raise
        except Exception as exc:
            raise OrcaPoolError(f"Cannot reach Orca sidecar at {base_url}: {exc}") from exc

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
            clean = bridge_url.strip().rstrip("/")
            if clean and not clean.lower().startswith(("http://", "https://")):
                raise ValueError(
                    f"The Orca bridge URL must start with http:// or https://: {clean}"
                )
            cfg.bridge_url = clean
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

        data = self._sidecar_request("POST", "/dispatch", cfg, "dispatch", json_body=payload)
        if not isinstance(data, dict):
            data = {}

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
        clean_id = _validate_dispatch_id(dispatch_id)
        clean_msg = message.strip()
        if not clean_msg:
            raise ValueError("Follow-up message cannot be empty.")
        cfg = self._load_config()
        response = self._sidecar_request(
            "POST",
            f"/workers/{clean_id}/send",
            cfg,
            "send",
            json_body={"message": clean_msg, "interrupt": interrupt},
        )
        return {"dispatch_id": clean_id, "sent": True, "response": response}

    def sync_worker(
        self,
        dispatch_id: str,
        session_store: AgentSessionStore,
        project: str,
    ) -> dict[str, Any]:
        """Read latest output from an Orca worker and sync it into Tab 5 unified remote timeline."""
        clean_id = _validate_dispatch_id(dispatch_id)
        cfg = self._load_config()
        payload_data = self._sidecar_request("GET", f"/workers/{clean_id}/read", cfg, "read")
        raw_data = payload_data.get("data", {}) if isinstance(payload_data, dict) else {}

        text_out = (_worker_text(raw_data) if isinstance(raw_data, dict) else str(raw_data)).strip()
        worker = next((w for w in cfg.workers if w.get("dispatch_id") == clean_id), None)
        provider = str(worker.get("provider", "claude")) if worker else "claude"

        sync_res = process_remote_sync_event(
            payload={
                "provider": provider,
                "native_session_id": f"orca:{clean_id}",
                "assistant_message": text_out[:4000],
                "orca_dispatch_id": clean_id,
            },
            session_store=session_store,
            repo_path=self.repo_path,
            project=project,
        )
        return {"dispatch_id": clean_id, "synced": True, "session": sync_res}

    def stop_worker(self, dispatch_id: str, release: bool = False) -> dict[str, Any]:
        """Stop or release an Orca worker on the external ai-agents box."""
        clean_id = _validate_dispatch_id(dispatch_id)
        cfg = self._load_config()
        self._sidecar_request(
            "DELETE",
            f"/workers/{clean_id}",
            cfg,
            "stop",
            params={"release": "true" if release else "false"},
            expect_json=False,
        )
        for w in cfg.workers:
            if w.get("dispatch_id") == clean_id:
                w["status"] = "released" if release else "stopped"
        self._save_config(cfg)
        return {"dispatch_id": clean_id, "status": "released" if release else "stopped"}
