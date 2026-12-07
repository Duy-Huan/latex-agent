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

    def list_worktrees(self) -> list[dict[str, object]]:
        """Inspect attached Git worktrees with ahead/behind counts and changed .tex files."""
        raw = self._run(["worktree", "list", "--porcelain"])
        current_branch = self._run(["rev-parse", "--abbrev-ref", "HEAD"])
        entries: list[dict[str, object]] = []
        blocks = [b.strip() for b in raw.split("\n\n") if b.strip()]
        for idx, block in enumerate(blocks):
            wt_path_str = ""
            head_sha = ""
            branch_name = ""
            for line in block.splitlines():
                if line.startswith("worktree "):
                    wt_path_str = line[len("worktree ") :].strip()
                elif line.startswith("HEAD "):
                    head_sha = line[len("HEAD ") :].strip()[:7]
                elif line.startswith("branch refs/heads/"):
                    branch_name = line[len("branch refs/heads/") :].strip()
                elif line == "detached":
                    branch_name = f"detached@{head_sha}"
            wt_path = Path(wt_path_str).resolve()
            is_current = wt_path == self.repo_path

            # Dirty files inside this worktree
            dirty_proc = subprocess.run(
                ["git", "-C", str(wt_path), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=False,
            )
            dirty_files = [
                ln[3:].strip()
                for ln in dirty_proc.stdout.splitlines()
                if len(ln) > 3 and ln[3:].strip()
            ]
            dirty_tex_files = [
                f for f in dirty_files if f.endswith((".tex", ".bib", ".cls", ".sty"))
            ]

            ahead = 0
            behind = 0
            changed_files: list[str] = []
            if branch_name and not branch_name.startswith("detached@") and not is_current:
                cnt_proc = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "rev-list",
                        "--left-right",
                        "--count",
                        f"HEAD...{branch_name}",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if cnt_proc.returncode == 0 and "\t" in cnt_proc.stdout.strip():
                    left_s, right_s = cnt_proc.stdout.strip().split("\t", 1)
                    behind = int(left_s)
                    ahead = int(right_s)

                diff_proc = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "diff",
                        "--name-only",
                        f"HEAD...{branch_name}",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if diff_proc.returncode == 0:
                    changed_files = [
                        ln.strip() for ln in diff_proc.stdout.splitlines() if ln.strip()
                    ]

            changed_tex_files = [
                f for f in changed_files if f.endswith((".tex", ".bib", ".cls", ".sty"))
            ]
            last_msg_proc = subprocess.run(
                ["git", "-C", str(wt_path), "log", "-1", "--pretty=format:%s"],
                capture_output=True,
                text=True,
                check=False,
            )
            last_commit = last_msg_proc.stdout.strip() if last_msg_proc.returncode == 0 else ""

            if dirty_files:
                freshness = "dirty"
            elif ahead > 0 and behind > 0:
                freshness = "diverged"
            elif ahead > 0:
                freshness = "ahead"
            else:
                freshness = "synced"

            entries.append(
                {
                    "path": str(wt_path),
                    "name": wt_path.name,
                    "branch": branch_name or current_branch,
                    "head_sha": head_sha,
                    "is_main": idx == 0,
                    "is_current": is_current,
                    "ahead": ahead,
                    "behind": behind,
                    "dirty_files": dirty_files,
                    "dirty_tex_files": dirty_tex_files,
                    "changed_files": changed_files,
                    "changed_tex_files": changed_tex_files,
                    "last_commit": last_commit,
                    "freshness": freshness,
                }
            )
        return entries

    def file_freshness(self, file_path: str) -> dict[str, object]:
        """Check if any sibling Git worktree has newer commits or active edits for file_path."""
        norm = file_path.strip().lstrip("./")
        worktrees = self.list_worktrees()
        warnings: list[dict[str, object]] = []
        for wt in worktrees:
            if wt["is_current"]:
                continue
            dirty_list = list(wt["dirty_files"]) if isinstance(wt["dirty_files"], list) else []
            changed_list = (
                list(wt["changed_files"]) if isinstance(wt["changed_files"], list) else []
            )
            ahead_cnt = int(wt["ahead"]) if isinstance(wt["ahead"], int) else 0
            in_dirty = norm in dirty_list
            in_ahead = ahead_cnt > 0 and norm in changed_list
            if in_dirty or in_ahead:
                warnings.append(
                    {
                        "worktree": wt["name"],
                        "path": wt["path"],
                        "branch": wt["branch"],
                        "ahead": ahead_cnt,
                        "dirty": in_dirty,
                        "freshness": wt["freshness"],
                        "last_commit": wt["last_commit"],
                    }
                )
        return {
            "path": norm,
            "is_stale": bool(warnings),
            "warning_count": len(warnings),
            "warnings": warnings,
        }

    def worktree_diff(self, target_branch: str, file_path: str | None = None) -> str:
        """Return git diff between current HEAD and a sibling worktree branch."""
        args = ["diff", f"HEAD...{target_branch}"]
        if file_path:
            args.extend(["--", file_path])
        return self._run(args)

    def merge_branch(self, branch: str) -> dict[str, object]:
        """Safely auto-backup and merge a sibling worktree branch into the active branch."""
        clean_branch = branch.strip()
        if not clean_branch:
            raise GitError("Branch name cannot be empty.")
        backup_sha = self.auto_backup(label=f"pre-merge-{clean_branch}")
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(self.repo_path),
                "merge",
                "--no-ff",
                clean_branch,
                "-m",
                f"merge(leafgit): integrate worktree branch '{clean_branch}'",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            subprocess.run(
                ["git", "-C", str(self.repo_path), "merge", "--abort"],
                capture_output=True,
                text=True,
                check=False,
            )
            raise GitError(
                f"Merge conflict while integrating '{clean_branch}' (auto-aborted cleanly): "
                f"{(proc.stderr or proc.stdout).strip()}"
            )
        new_sha = self._run(["rev-parse", "--short", "HEAD"])
        return {
            "merged_branch": clean_branch,
            "backup_sha": backup_sha,
            "head_sha": new_sha,
            "summary": proc.stdout.strip(),
        }
