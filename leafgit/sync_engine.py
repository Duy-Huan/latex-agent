"""Bidirectional 3-way Git merge sync engine, SHA-256 incremental hashing, and AutoSyncDaemon."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from leafgit.event_bus import EventBus, SyncEvent
from leafgit.git_ops import GitManager
from leafgit.overleaf_wrapper import (
    IGNORED_DIRS,
    IGNORED_SUFFIXES,
    OverleafAuthError,
    OverleafClient,
)
from leafgit.registry import ProjectRegistry

OVERLEAF_BRANCH = "leafgit/overleaf-remote"


class SyncState(BaseModel):
    """Persisted SHA-256 hash snapshot for incremental Overleaf syncing."""

    last_synced_at: str | None = None
    file_hashes: dict[str, str] = Field(default_factory=dict)


class SyncPlan(BaseModel):
    """Dry-run preview of incremental changes between local Git worktree and Overleaf."""

    to_push: list[str] = Field(default_factory=list)
    to_delete_remote: list[str] = Field(default_factory=list)
    only_remote: list[str] = Field(default_factory=list)


class SyncReport(BaseModel):
    """Result of a 3-way bidirectional sync run."""

    status: Literal["synced", "conflict", "auth_error"]
    project: str
    pulled_files: list[str] = Field(default_factory=list)
    pushed_files: list[str] = Field(default_factory=list)
    deleted_remote: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    message: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


def compute_file_hashes(repo_root: Path) -> dict[str, str]:
    """Compute SHA-256 hashes for all tracked/source files in repo_root."""
    root = repo_root.resolve()
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if path.name.endswith(".synctex.gz") or path.suffix.lower() in IGNORED_SUFFIXES:
            continue
        hashes[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


class SyncEngine:
    """Coordinates 3-way Git merge + incremental SHA-256 sync with Overleaf."""

    def __init__(
        self,
        repo_path: Path,
        overleaf_id: str,
        project_name: str,
        overleaf_client: OverleafClient | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self.repo_path = repo_path.resolve()
        self.overleaf_id = overleaf_id
        self.project_name = project_name
        self.overleaf = overleaf_client if overleaf_client is not None else OverleafClient()
        self.bus = event_bus if event_bus is not None else EventBus()
        self.git = GitManager(self.repo_path)
        self.state_path = self.repo_path / ".leafgit" / "sync_state.json"

    def load_sync_state(self) -> SyncState:
        """Load persisted SHA-256 sync state from .leafgit/sync_state.json."""
        if not self.state_path.exists():
            return SyncState()
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return SyncState.model_validate(raw)
        except (json.JSONDecodeError, ValueError):
            return SyncState()

    def save_sync_state(self, file_hashes: dict[str, str]) -> SyncState:
        """Persist updated SHA-256 file hashes."""
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        state = SyncState(
            last_synced_at=datetime.now(UTC).isoformat(),
            file_hashes=file_hashes,
        )
        self.state_path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        return state

    def dry_run_plan(self) -> SyncPlan:
        """Compute incremental push/delete/pull preview without modifying files."""
        prev_hashes = self.load_sync_state().file_hashes
        curr_hashes = compute_file_hashes(self.repo_path)
        remote_files = self.overleaf.list_files(self.overleaf_id)
        remote_paths = {
            str(item.get("path", "")).lstrip("/") for item in remote_files if item.get("path")
        }

        to_push = sorted(
            rel
            for rel, digest in curr_hashes.items()
            if prev_hashes.get(rel) != digest or rel not in remote_paths
        )
        to_delete_remote = sorted(
            rel for rel in remote_paths if rel not in curr_hashes and bool(prev_hashes)
        )
        only_remote = sorted(rel for rel in remote_paths if rel not in curr_hashes)
        return SyncPlan(
            to_push=to_push,
            to_delete_remote=to_delete_remote,
            only_remote=only_remote,
        )

    def _branch_exists(self, branch_name: str) -> bool:
        proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "rev-parse", "--verify", branch_name],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0

    def _ensure_gitignore_leafgit(self) -> None:
        gitignore = self.repo_path / ".gitignore"
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        if ".leafgit/" not in existing.splitlines():
            sep = "" if (not existing or existing.endswith("\n")) else "\n"
            gitignore.write_text(f"{existing}{sep}.leafgit/\n", encoding="utf-8")

    def sync_bidirectional(self, push_github: bool = True) -> SyncReport:
        """Perform 3-way Git merge between local branch and Overleaf, then incremental push."""
        self._ensure_gitignore_leafgit()
        user_branch = self.git.status().branch
        self.git.auto_backup("pre-3way-sync")

        # 1. Switch to or create the dedicated Overleaf tracking branch
        if self._branch_exists(OVERLEAF_BRANCH):
            self.git._run(["checkout", OVERLEAF_BRANCH])
        else:
            self.git._run(["checkout", "-b", OVERLEAF_BRANCH])

        # 2. Pull Overleaf snapshot into OVERLEAF_BRANCH & commit
        pulled = self.overleaf.pull(self.overleaf_id, self.repo_path, mirror=True)
        self.git.commit("sync(overleaf): pull snapshot from Overleaf", add_all=True)

        # 3. Switch back to user branch and 3-way merge
        self.git._run(["checkout", user_branch])
        merge_proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "merge", "--no-edit", OVERLEAF_BRANCH],
            capture_output=True,
            text=True,
            check=False,
        )

        if merge_proc.returncode != 0:
            conflict_out = self.git._run(["diff", "--name-only", "--diff-filter=U"])
            conflicts = [line for line in conflict_out.splitlines() if line]
            self.git._run(["merge", "--abort"])
            report = SyncReport(
                status="conflict",
                project=self.project_name,
                pulled_files=pulled,
                conflicts=conflicts,
                message=f"Merge conflict in: {', '.join(conflicts)}. Local changes preserved.",
            )
            self.bus.publish_sync(
                SyncEvent(
                    event_type="sync_conflict",
                    project=self.project_name,
                    message=report.message,
                    payload={"conflicts": conflicts},
                )
            )
            return report

        # 4. Optionally push merged commits to GitHub
        if push_github:
            self.git.push(branch=user_branch)

        # 5. Incremental push only changed/new files + mirror remote deletions
        prev_hashes = self.load_sync_state().file_hashes
        curr_hashes = compute_file_hashes(self.repo_path)
        remote_files = self.overleaf.list_files(self.overleaf_id)
        remote_by_path = {
            str(item.get("path", "")).lstrip("/"): item for item in remote_files if item.get("path")
        }

        changed_files = sorted(
            rel
            for rel, digest in curr_hashes.items()
            if prev_hashes.get(rel) != digest or rel not in remote_by_path
        )
        pushed = (
            self.overleaf.push(self.overleaf_id, self.repo_path, files=changed_files, mirror=False)
            if changed_files
            else []
        )

        deleted_remote: list[str] = []
        for remote_path, item in remote_by_path.items():
            doc_id = item.get("id")
            if remote_path not in curr_hashes and doc_id:
                self.overleaf._run(["delete-doc", self.overleaf_id, str(doc_id)])
                deleted_remote.append(remote_path)

        # 6. Persist updated hashes & emit event
        self.save_sync_state(curr_hashes)
        report = SyncReport(
            status="synced",
            project=self.project_name,
            pulled_files=pulled,
            pushed_files=pushed,
            deleted_remote=sorted(deleted_remote),
            message=(
                f"3-way synced: pulled={len(pulled)}, pushed={len(pushed)}, "
                f"deleted_remote={len(deleted_remote)}"
            ),
        )
        self.bus.publish_sync(
            SyncEvent(
                event_type="sync_completed",
                project=self.project_name,
                message=report.message,
                payload=report.model_dump(),
            )
        )
        return report


class AutoSyncDaemon:
    """Background async daemon that periodically runs 3-way sync for the active project."""

    def __init__(
        self,
        config_dir: Path | None = None,
        event_bus: EventBus | None = None,
        overleaf_client_factory: Callable[[], OverleafClient] = OverleafClient,
    ) -> None:
        self.config_dir = config_dir
        self.bus = event_bus if event_bus is not None else EventBus(config_dir=config_dir)
        self._ol_factory = overleaf_client_factory
        self._task: asyncio.Task[None] | None = None
        self.interval_seconds: int = 300
        self.push_github: bool = True
        self.last_report: SyncReport | None = None

    def run_once(self, push_github: bool | None = None) -> SyncReport | None:
        """Execute one 3-way sync cycle for the currently active project."""
        reg = ProjectRegistry(config_dir=self.config_dir)
        proj = reg.get_active()
        if proj is None:
            return None
        engine = SyncEngine(
            repo_path=proj.path,
            overleaf_id=proj.overleaf_id,
            project_name=proj.name,
            overleaf_client=self._ol_factory(),
            event_bus=self.bus,
        )
        use_gh = self.push_github if push_github is None else push_github
        try:
            report = engine.sync_bidirectional(push_github=use_gh)
        except OverleafAuthError as exc:
            report = SyncReport(
                status="auth_error",
                project=proj.name,
                message=f"Overleaf session expired: {exc}",
            )
            self.bus.publish_sync(
                SyncEvent(
                    event_type="session_expired",
                    project=proj.name,
                    message=report.message,
                )
            )
        self.last_report = report
        return report

    async def _loop(self) -> None:
        while True:
            self.run_once()
            await asyncio.sleep(self.interval_seconds)

    def start(self, interval_seconds: int = 300, push_github: bool = True) -> None:
        """Start the periodic auto-sync background loop."""
        self.interval_seconds = interval_seconds
        self.push_github = push_github
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stop the background auto-sync loop gracefully."""
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    def status(self) -> dict[str, Any]:
        """Return current daemon state and last sync report."""
        running = self._task is not None and not self._task.done()
        return {
            "running": running,
            "interval_seconds": self.interval_seconds,
            "push_github": self.push_github,
            "last_report": self.last_report.model_dump() if self.last_report else None,
        }
