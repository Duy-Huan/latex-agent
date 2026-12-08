"""Bidirectional 3-way Git merge sync engine, SHA-256 incremental hashing, and AutoSyncDaemon."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import subprocess
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from leafgit.event_bus import EventBus, FileLock, SyncEvent
from leafgit.fsutil import atomic_write_bytes, atomic_write_text
from leafgit.git_ops import GitError, GitManager
from leafgit.overleaf_wrapper import (
    TEXT_SUFFIXES,
    OverleafAuthError,
    OverleafClient,
    OverleafError,
    is_ignored_path,
    is_local_only,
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


def _remote_index(remote_files: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("path", "")).lstrip("/"): item for item in remote_files if item.get("path")
    }


def _changed_since(
    prev: dict[str, str], curr: dict[str, str], remote: dict[str, dict[str, Any]]
) -> list[str]:
    return sorted(
        rel for rel, digest in curr.items() if prev.get(rel) != digest or rel not in remote
    )


def _lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def compute_file_hashes(repo_root: Path) -> dict[str, str]:
    """Compute SHA-256 hashes for all tracked/source files in repo_root."""
    root = repo_root.resolve()
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if not is_ignored_path(rel):
            data = path.read_bytes()
            if path.suffix.lower() in TEXT_SUFFIXES:
                data = _lf(data)  # Overleaf stores documents with LF line endings
            hashes[rel] = hashlib.sha256(data).hexdigest()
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
        self.kept_remote: list[str] = []  # remote-only files the last push left alone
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
        state = SyncState(
            last_synced_at=datetime.now(UTC).isoformat(),
            file_hashes=file_hashes,
        )
        atomic_write_text(self.state_path, state.model_dump_json(indent=2))
        return state

    def dry_run_plan(self) -> SyncPlan:
        """Compute incremental push/delete/pull preview without modifying files."""
        prev_hashes = self.load_sync_state().file_hashes
        curr_hashes = compute_file_hashes(self.repo_path)
        remote = _remote_index(self.overleaf.list_files(self.overleaf_id))
        only_remote = sorted(
            rel for rel in remote if rel not in curr_hashes and not is_ignored_path(rel)
        )
        return SyncPlan(
            to_push=_changed_since(prev_hashes, curr_hashes, remote),
            to_delete_remote=only_remote if prev_hashes else [],
            only_remote=only_remote,
        )

    def _branch_exists(self, branch_name: str) -> bool:
        return self.git.run_raw(["rev-parse", "--verify", branch_name]).returncode == 0

    def _ensure_gitignore_leafgit(self) -> None:
        gitignore = self.repo_path / ".gitignore"
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        if ".leafgit/" not in existing.splitlines():
            sep = "" if (not existing or existing.endswith("\n")) else "\n"
            gitignore.write_text(f"{existing}{sep}.leafgit/\n", encoding="utf-8")

    def _publish(self, event_type: str, message: str, payload: dict[str, Any]) -> None:
        self.bus.publish_sync(
            SyncEvent(
                event_type=event_type,
                project=self.project_name,
                message=message,
                payload=payload,
            )
        )

    def _ignored_files(self) -> dict[str, bytes]:
        listing = self.git._run(["ls-files", "-z", "--others", "--ignored", "--exclude-standard"])
        return {
            rel: (self.repo_path / rel).read_bytes()
            for rel in listing.split("\0")
            if rel and not is_ignored_path(rel) and (self.repo_path / rel).is_file()
        }

    def _unverified(self, hashes: dict[str, str]) -> list[str]:
        """Download Overleaf again and list local files it does not hold as they are here.

        The CLI can report success for a change the server refused; trusting it would make
        the next merge treat the missing file as deleted on Overleaf.
        """
        with tempfile.TemporaryDirectory(prefix="leafgit_verify_") as tmp:
            self.overleaf.pull(self.overleaf_id, Path(tmp), mirror=False)
            remote = compute_file_hashes(Path(tmp))
        return [
            rel
            for rel, digest in hashes.items()
            if remote.get(rel) != digest and (rel in remote or not is_local_only(rel))
        ]

    def _pull_keeping_crlf(self) -> list[str]:
        """Mirror Overleaf into the worktree, keeping CRLF in files that use it here.

        Overleaf returns every document with LF, which would otherwise rewrite all lines of
        a Windows-style file and conflict with any local edit.
        """
        crlf = [
            path
            for path in self.repo_path.rglob("*")
            if path.suffix.lower() in TEXT_SUFFIXES
            and not is_ignored_path(path.relative_to(self.repo_path).as_posix())
            and path.is_file()
            and b"\r\n" in path.read_bytes()
        ]
        pulled = self.overleaf.pull(self.overleaf_id, self.repo_path, mirror=True)
        for path in crlf:
            if path.is_file():
                atomic_write_bytes(path, _lf(path.read_bytes()).replace(b"\n", b"\r\n"))
        return pulled

    def _pull_snapshot(self, user_branch: str) -> list[str]:
        """Commit the Overleaf snapshot on the tracking branch, then always return home."""
        exists = self._branch_exists(OVERLEAF_BRANCH)
        # Capture ignored files on user_branch: the tracking branch may have an older .gitignore.
        ignored = self._ignored_files()
        # A first snapshot shares no history with the user branch: differing files then
        # conflict instead of silently replacing newer local work with Overleaf's copy.
        self.git._run(["checkout", *([] if exists else ["--orphan"]), OVERLEAF_BRANCH])
        discard = False
        try:
            pulled = self._pull_keeping_crlf()
            # Never commit locally ignored paths on the tracking branch, or the merge refuses them.
            for rel in ignored:
                (self.repo_path / rel).unlink(missing_ok=True)
            self.git.commit("sync(overleaf): pull snapshot from Overleaf", add_all=True)
        except BaseException:
            if exists:
                # Keep the half-written snapshot recoverable and off the user's branch.
                self.git.run_raw(["stash", "push", "-u", "-m", "leafgit: failed Overleaf pull"])
            else:
                # An unborn branch cannot stash: commit the leftovers there and drop it.
                self.git.commit("sync(overleaf): failed first pull", add_all=True)
                discard = True
            raise
        finally:
            self.git._run(["checkout", user_branch])
            if discard:
                self.git._run(["branch", "-D", OVERLEAF_BRANCH])
            for rel, data in ignored.items():
                atomic_write_bytes(self.repo_path / rel, data)
        return pulled

    def _abort_conflicted_merge(self, pulled: list[str], error_detail: str = "") -> SyncReport:
        conflict_out = self.git._run(["diff", "--name-only", "--diff-filter=U"])
        conflicts = [line for line in conflict_out.splitlines() if line]
        self.git.run_raw(["merge", "--abort"])
        if not conflicts:
            raise GitError(error_detail or f"git merge {OVERLEAF_BRANCH} failed")
        report = SyncReport(
            status="conflict",
            project=self.project_name,
            pulled_files=pulled,
            conflicts=conflicts,
            message=(
                f"Merge conflict in: {', '.join(conflicts)}. Local changes preserved. "
                f"Resolve with `git merge --allow-unrelated-histories {OVERLEAF_BRANCH}`, "
                "commit, then sync again."
            ),
        )
        self._publish("sync_conflict", report.message, {"conflicts": conflicts})
        return report

    def _merge_github(self, branch: str) -> SyncReport | None:
        """Bring in commits pushed from other machines; return a report on conflict."""
        if self.git.run_raw(["fetch", "origin", branch]).returncode != 0:
            return None  # nothing to fetch yet; a real remote problem surfaces on push
        proc = self.git.run_raw(["merge", "--no-edit", "FETCH_HEAD"])
        if proc.returncode == 0:
            return None
        conflicts = [
            line
            for line in self.git._run(["diff", "--name-only", "--diff-filter=U"]).splitlines()
            if line
        ]
        self.git.run_raw(["merge", "--abort"])
        if not conflicts:
            raise GitError(proc.stderr.strip() or proc.stdout.strip() or "git merge failed")
        report = SyncReport(
            status="conflict",
            project=self.project_name,
            conflicts=conflicts,
            message=(
                f"Conflict with GitHub in: {', '.join(conflicts)}. Local changes preserved. "
                f"Resolve with `git pull origin {branch}`, commit, then sync again."
            ),
        )
        self._publish("sync_conflict", report.message, {"conflicts": conflicts})
        return report

    def _is_git_ignored(self, rel: str) -> bool:
        return self.git.run_raw(["check-ignore", "--", rel]).returncode == 0

    def _snapshot_blob(self, rel: str) -> tuple[str, str] | None:
        raw = self.git.run_raw(["ls-tree", "-r", "-z", OVERLEAF_BRANCH, "--", rel]).stdout
        for entry in (part for part in raw.split("\0") if part):
            meta, path = entry.split("\t", 1)
            if path == rel:
                parts = meta.split()
                return parts[0], parts[2]
        return None

    def _git_with_index(self, index_file: Path, args: list[str]) -> str:
        env = {**os.environ, "GIT_INDEX_FILE": str(index_file)}
        return subprocess.run(
            ["git", "-C", str(self.repo_path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=True,
        ).stdout.strip()

    def _is_current_base(self, tree: str) -> bool:
        """True if the tracking branch already holds this tree and HEAD has merged it."""
        if not self._branch_exists(OVERLEAF_BRANCH):
            return False
        merged = ["merge-base", "--is-ancestor", OVERLEAF_BRANCH, "HEAD"]
        return (
            self.git.run_raw(merged).returncode == 0
            and self.git._run(["rev-parse", f"{OVERLEAF_BRANCH}^{{tree}}"]) == tree
        )

    def _advance_overleaf_base(self, unsynced: list[str]) -> None:
        """Advance the tracking branch merge base to match what Overleaf actually holds."""
        tracked = [rel for rel in unsynced if not self._is_git_ignored(rel)]
        if not tracked:
            # Overleaf now matches HEAD: make it the base of the next 3-way merge.
            self.git._run(["branch", "-f", OVERLEAF_BRANCH, "HEAD"])
            return

        with tempfile.TemporaryDirectory(prefix="leafgit_idx_") as tmp:
            index_file = Path(tmp) / "index"
            self._git_with_index(index_file, ["read-tree", "HEAD"])
            to_add: list[tuple[str, str, str]] = []
            for rel in tracked:
                blob = self._snapshot_blob(rel)
                if blob is None:
                    self._git_with_index(index_file, ["update-index", "--force-remove", "--", rel])
                else:
                    to_add.append((blob[0], blob[1], rel))
            for mode, oid, rel in to_add:
                self._git_with_index(
                    index_file, ["update-index", "--add", "--cacheinfo", f"{mode},{oid},{rel}"]
                )
            tree = self._git_with_index(index_file, ["write-tree"])

        if self._is_current_base(tree):
            return  # Nothing moved since the last sync: adding commits would only pile up.

        base = self.git._run(
            ["commit-tree", tree, "-p", "HEAD", "-m", "sync(overleaf): advance base for unsynced"]
        )
        # Make base an ancestor of both branches while keeping HEAD's tree untouched locally.
        self.git._run(["merge", "-s", "ours", "--no-ff", "--no-edit", base])
        self.git._run(["branch", "-f", OVERLEAF_BRANCH, base])

    def _git_ignored(self, paths: list[str]) -> set[str]:
        """Which of these paths Git ignores, whether or not they exist locally."""
        if not paths:
            return set()
        proc = self.git.run_raw(
            ["-c", "core.quotePath=false", "check-ignore", "--no-index", "--", *paths]
        )
        return set(proc.stdout.splitlines())

    def _push_to_overleaf(
        self, pulled: list[str]
    ) -> tuple[list[str], list[str], dict[str, str], list[str]]:
        """Push changes and mirror deletions; return (pushed, deleted, hashes, unsynced)."""
        prev_hashes = self.load_sync_state().file_hashes
        curr_hashes = compute_file_hashes(self.repo_path)
        remote = _remote_index(self.overleaf.list_files(self.overleaf_id))

        changed = _changed_since(prev_hashes, curr_hashes, remote)
        pushed = (
            self.overleaf.push(self.overleaf_id, self.repo_path, files=changed, mirror=False)
            if changed
            else []
        )

        unsynced: list[str] = list(getattr(self.overleaf, "skipped", []))
        for rel in unsynced:
            curr_hashes.pop(rel, None)  # retry on the next sync
        # The mirror never deletes local-only files, so failing to send one is harmless.
        unsynced = [r for r in unsynced if r in remote or not is_local_only(r)]

        # Only what this sync has seen and merged can count as deleted here: a file added on
        # Overleaf since the download, or one Git ignores, is absent for another reason.
        # Ignored files are never hashed locally, so their absence is not a deletion either.
        seen = set(pulled)
        gone = [
            path
            for path in remote
            if path in seen
            and path not in curr_hashes
            and path not in unsynced
            and not is_ignored_path(path)
        ]
        ignored = self._git_ignored(gone)
        deleted: list[str] = []
        for remote_path in gone:
            if remote_path in ignored:
                continue
            args = OverleafClient.delete_args(self.overleaf_id, remote[remote_path])
            if args is None:
                unsynced.append(remote_path)  # no id from the CLI, so it cannot be deleted
                continue
            self.overleaf._run(args)
            deleted.append(remote_path)
        return pushed, sorted(deleted), curr_hashes, sorted(unsynced)

    def _lock(self) -> FileLock:
        # Web requests, the daemon and the CLI all switch branches: allow one sync per repo.
        repo_key = hashlib.sha256(str(self.repo_path).encode()).hexdigest()[:16]
        return FileLock(self.bus.config_dir / f"sync-{repo_key}.lock")

    def _record_synced(self, unsynced: list[str]) -> None:
        """After a one-way transfer, make HEAD the base of the next 3-way merge."""
        hashes = compute_file_hashes(self.repo_path)
        for rel in unsynced:
            hashes.pop(rel, None)
        self.save_sync_state(hashes)
        if self.git.status().branch != OVERLEAF_BRANCH:
            self._advance_overleaf_base([r for r in unsynced if not is_local_only(r)])

    def mirror_pull(self, backup: bool = True) -> tuple[str | None, list[str]]:
        """Make the worktree match Overleaf; return (backup commit, pulled files).

        Git-ignored files are left alone: no backup commit could restore them.
        """
        with self._lock():
            backup_sha = None
            if backup:
                self._ensure_gitignore_leafgit()
                backup_sha = self.git.auto_backup("pre-pull")
            ignored = self._ignored_files() if self.git.is_repo() else {}
            try:
                files = self._pull_keeping_crlf()
                if backup:
                    # The pulled .gitignore may differ: never commit what was ignored here.
                    for rel in ignored:
                        (self.repo_path / rel).unlink(missing_ok=True)
                    self.git.auto_backup("overleaf-pull")
            finally:
                for rel, data in ignored.items():
                    atomic_write_bytes(self.repo_path / rel, data)
            if backup:
                self._record_synced([])
            return backup_sha, files

    def _synced_paths(self) -> set[str]:
        """Files of the last Overleaf state merged here; none before the first sync.

        The merge base, not the tracking branch: after a conflict that branch also holds
        files from Overleaf that never reached the user.
        """
        base = self.git.run_raw(["merge-base", "HEAD", OVERLEAF_BRANCH])
        if base.returncode != 0:
            return set()
        listing = self.git._run(["ls-tree", "-r", "-z", "--name-only", base.stdout.strip()])
        return {path for path in listing.split("\0") if path}

    def _delete_removed(self, synced: set[str]) -> list[str]:
        """Delete synced files that are gone locally; return other remote-only files."""
        remote = _remote_index(self.overleaf.list_files(self.overleaf_id))
        local = compute_file_hashes(self.repo_path)
        extra = [path for path in remote if path not in local and not is_ignored_path(path)]
        ignored = self._git_ignored(extra)
        kept: list[str] = []
        for path in extra:
            args = OverleafClient.delete_args(self.overleaf_id, remote[path])
            if path in synced and path not in ignored and args:
                self.overleaf._run(args)
            else:
                kept.append(path)
        return sorted(kept)

    def mirror_push(self) -> list[str]:
        """Send the worktree to Overleaf and commit what was sent; return the pushed files.

        Only files removed here since the last sync are deleted there. Others that exist only
        on Overleaf stay and are listed in `kept_remote`.
        """
        with self._lock():
            self._ensure_gitignore_leafgit()
            files = self.overleaf.push(self.overleaf_id, self.repo_path, mirror=False)
            skipped = list(getattr(self.overleaf, "skipped", []))
            self.kept_remote = self._delete_removed(self._synced_paths())
            hashes = compute_file_hashes(self.repo_path)
            for rel in skipped:
                hashes.pop(rel, None)
            try:
                missing = self._unverified(hashes)
            except OverleafError:
                return files  # unknown what arrived: keep the old base
            self.git.auto_backup("overleaf-push")
            self._record_synced(sorted({*skipped, *missing}))
            return files

    def sync_bidirectional(self, push_github: bool = True) -> SyncReport:
        """Perform 3-way Git merge between local branch and Overleaf, then incremental push."""
        with self._lock():
            return self._sync_locked(push_github)

    def _sync_locked(self, push_github: bool) -> SyncReport:
        self._ensure_gitignore_leafgit()
        user_branch = self.git.status().branch
        if user_branch in ("HEAD", OVERLEAF_BRANCH):
            raise GitError(f"Check out your working branch before syncing (now on {user_branch}).")
        self.git.auto_backup("pre-3way-sync")
        if push_github and (conflict := self._merge_github(user_branch)):
            return conflict

        pulled = self._pull_snapshot(user_branch)
        merge = ["merge", "--no-edit", "--allow-unrelated-histories", OVERLEAF_BRANCH]
        merge_proc = self.git.run_raw(merge)
        if merge_proc.returncode != 0:
            return self._abort_conflicted_merge(
                pulled, merge_proc.stderr.strip() or merge_proc.stdout.strip()
            )

        if push_github:
            self.git.push(branch=user_branch)

        pushed, deleted, hashes, unsynced = self._push_to_overleaf(pulled)
        try:
            missing = self._unverified(hashes)
            verified = True
        except OverleafError:
            missing, verified = [], False
        for rel in missing:
            del hashes[rel]  # push it again next time
        unsynced = sorted({*unsynced, *missing})
        self.save_sync_state(hashes)
        if verified:
            head = self.git._run(["rev-parse", "HEAD"])
            self._advance_overleaf_base(unsynced)
            if push_github and self.git._run(["rev-parse", "HEAD"]) != head:
                self.git.push(branch=user_branch)
        report = SyncReport(
            status="synced",
            project=self.project_name,
            pulled_files=pulled,
            pushed_files=pushed,
            deleted_remote=deleted,
            message=(
                f"3-way synced: pulled={len(pulled)}, pushed={len(pushed)}, "
                f"deleted_remote={len(deleted)}"
                + (f"; not synced (do it on Overleaf): {', '.join(unsynced)}" if unsynced else "")
            ),
        )
        self._publish("sync_completed", report.message, report.model_dump())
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
            try:
                # Sync is blocking subprocess work; keep the web server's event loop responsive.
                await asyncio.to_thread(self.run_once)
            except Exception as exc:  # one failed cycle must not end auto-sync silently
                self.bus.publish_sync(
                    SyncEvent(event_type="sync_error", message=f"Auto-sync failed: {exc}")
                )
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
