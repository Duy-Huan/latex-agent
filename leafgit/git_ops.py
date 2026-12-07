"""Git operations manager for local paper repositories."""

from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import BaseModel, Field


class GitError(Exception):
    """Raised when a git command fails."""


class GitStatus(BaseModel):
    """Structured working tree status for a Git repository."""

    branch: str
    clean: bool
    modified: list[str] = Field(default_factory=list)
    untracked: list[str] = Field(default_factory=list)
    staged: list[str] = Field(default_factory=list)


class GitManager:
    """Wrapper around local git CLI operations for a single paper repository."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()

    def _run(self, args: list[str]) -> str:
        proc = subprocess.run(
            ["git", "-C", str(self.repo_path), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise GitError(proc.stderr.strip() or proc.stdout.strip() or f"git {args} failed")
        return proc.stdout.strip()

    def is_repo(self) -> bool:
        """Return True if repo_path is inside a valid Git working tree."""
        proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0 and proc.stdout.strip() == "true"

    def status(self) -> GitStatus:
        """Return structured branch and file status."""
        branch = self._run(["rev-parse", "--abbrev-ref", "HEAD"])
        raw = subprocess.run(
            ["git", "-C", str(self.repo_path), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout

        modified: list[str] = []
        untracked: list[str] = []
        staged: list[str] = []

        for line in raw.splitlines():
            index_status = line[0]
            worktree_status = line[1]
            filename = line[3:]
            if index_status == "?" and worktree_status == "?":
                untracked.append(filename)
            else:
                if index_status not in (" ", "?"):
                    staged.append(filename)
                if worktree_status not in (" ", "?"):
                    modified.append(filename)

        clean = not (modified or untracked or staged)
        return GitStatus(
            branch=branch,
            clean=clean,
            modified=modified,
            untracked=untracked,
            staged=staged,
        )

    def auto_backup(self, label: str = "pre-pull") -> str | None:
        """Create a safety commit if the working tree has uncommitted changes."""
        st = self.status()
        if st.clean:
            return None
        return self.commit(f"chore(leafgit): auto-backup ({label})", add_all=True)

    def commit(self, message: str, add_all: bool = True) -> str | None:
        """Stage and commit changes, returning the commit SHA or None if clean."""
        if add_all:
            self._run(["add", "-A"])
        staged_check = subprocess.run(
            ["git", "-C", str(self.repo_path), "diff", "--cached", "--quiet"],
            capture_output=True,
            text=True,
            check=False,
        )
        if staged_check.returncode == 0:
            return None
        self._run(["commit", "-m", message])
        return self._run(["rev-parse", "--short", "HEAD"])

    def push(self, remote: str = "origin", branch: str | None = None, tags: bool = False) -> str:
        """Push commits (and optionally tags) to the remote repository."""
        target_branch = branch or self.status().branch
        args = ["push", remote, target_branch]
        if tags:
            args.append("--tags")
        return self._run(args)

    def pull(self, remote: str = "origin", branch: str | None = None) -> str:
        """Pull latest commits from the remote repository."""
        target_branch = branch or self.status().branch
        return self._run(["pull", remote, target_branch])

    def diff(self, staged: bool = False, file_path: str | None = None) -> str:
        """Return git diff output for working tree or staged changes."""
        args = ["diff"]
        if staged:
            args.append("--cached")
        if file_path:
            args.extend(["--", file_path])
        return self._run(args)

    def log(self, limit: int = 10) -> list[dict[str, str]]:
        """Return recent commit history entries."""
        fmt = "%h%x1f%an%x1f%ad%x1f%s"
        raw = self._run(["log", f"-n{limit}", "--date=short", f"--pretty=format:{fmt}"])
        entries: list[dict[str, str]] = []
        for line in raw.splitlines():
            sha, author, date, message = line.split("\x1f", 3)
            entries.append({"sha": sha, "author": author, "date": date, "message": message})
        return entries

    def create_branch(self, name: str, checkout: bool = True) -> str:
        """Create a new Git branch, optionally checking it out."""
        if checkout:
            self._run(["checkout", "-b", name])
        else:
            self._run(["branch", name])
        return name

    def create_tag(self, tag: str, message: str | None = None) -> str:
        """Create a lightweight or annotated Git version tag."""
        if message:
            self._run(["tag", "-a", tag, "-m", message])
        else:
            self._run(["tag", tag])
        return tag

    def graph(self, limit: int = 30) -> list[dict[str, object]]:
        """Return Git commit graph entries with ASCII topology, refs, and parent SHAs."""
        marker = "__LGIT__"
        fmt = f"{marker}%h%x1f%p%x1f%D%x1f%an%x1f%ad%x1f%s"
        raw = self._run(
            ["log", "--all", "--graph", f"-n{limit}", "--date=short", f"--format={fmt}"]
        )
        entries: list[dict[str, object]] = []
        for line in raw.splitlines():
            if marker not in line:
                continue
            graph_part, rest = line.split(marker, 1)
            sha, parents_str, refs, author, date, message = rest.split("\x1f", 5)
            entries.append(
                {
                    "graph": graph_part,
                    "sha": sha,
                    "parents": parents_str.split() if parents_str else [],
                    "refs": refs,
                    "author": author,
                    "date": date,
                    "message": message,
                }
            )
        return entries

    def branches_and_tags(self) -> dict[str, object]:
        """Return current branch, all local branches, and all Git tags."""
        current = self._run(["rev-parse", "--abbrev-ref", "HEAD"])
        branches_raw = self._run(["branch", "--format=%(refname:short)"])
        tags_raw = self._run(["tag", "--sort=-creatordate"])
        return {
            "current_branch": current,
            "branches": [b for b in branches_raw.splitlines() if b],
            "tags": [t for t in tags_raw.splitlines() if t],
        }

    def worktree_tree(self) -> list[dict[str, str]]:
        """Return all repository files with their Git worktree status."""
        st = self.status()
        staged_set = set(st.staged)
        modified_set = set(st.modified)
        untracked_set = set(st.untracked)

        items: list[dict[str, str]] = []
        for path in sorted(self.repo_path.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(self.repo_path)
            if ".git" in rel.parts:
                continue
            rel_posix = rel.as_posix()
            if rel_posix in staged_set:
                file_status = "staged"
            elif rel_posix in modified_set:
                file_status = "modified"
            elif rel_posix in untracked_set:
                file_status = "untracked"
            else:
                file_status = "clean"
            items.append({"path": rel_posix, "status": file_status})
        return items
