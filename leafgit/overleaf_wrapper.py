"""Python wrapper around dylantmoore/overleaf-cli for Overleaf Free sync."""

from __future__ import annotations

import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any

AUTH_ERROR_MARKERS = (
    "401",
    "unauthorized",
    "session expired",
    "not logged in",
    "invalid cookie",
    "login required",
)

IGNORED_DIRS = {".git", ".leafgit", "__pycache__", ".venv", "node_modules"}
IGNORED_SUFFIXES = {
    ".aux",
    ".bbl",
    ".blg",
    ".fdb_latexmk",
    ".fls",
    ".log",
    ".out",
    ".pdf",
    ".synctex.gz",
    ".toc",
    ".lof",
    ".lot",
    ".nav",
    ".snm",
}
TEXT_SUFFIXES = {
    ".tex",
    ".bib",
    ".bst",
    ".cls",
    ".sty",
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    ".tikz",
}


class OverleafError(Exception):
    """Base exception for Overleaf CLI operations."""


class OverleafAuthError(OverleafError):
    """Raised when the Overleaf session cookie is missing or expired."""


class OverleafCommandError(OverleafError):
    """Raised when an overleaf-cli command fails."""


class OverleafClient:
    """Subprocess wrapper for the `overleaf` CLI (dylantmoore/overleaf-cli)."""

    def __init__(self, binary: str = "overleaf", timeout: int = 120) -> None:
        self.binary = binary
        self.timeout = timeout

    def _run(self, args: list[str]) -> str:
        cmd = [self.binary, *args]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise OverleafCommandError(
                f"overleaf-cli binary '{self.binary}' not found in PATH."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise OverleafCommandError(
                f"overleaf-cli command timed out after {self.timeout}s."
            ) from exc

        combined = f"{proc.stdout}\n{proc.stderr}".lower()
        if proc.returncode != 0:
            if any(marker in combined for marker in AUTH_ERROR_MARKERS):
                raise OverleafAuthError(
                    proc.stderr.strip() or proc.stdout.strip() or "Overleaf session expired."
                )
            raise OverleafCommandError(
                proc.stderr.strip() or proc.stdout.strip() or f"Command failed: {cmd}"
            )
        return proc.stdout.strip()

    def _parse_json(self, output: str) -> Any:
        try:
            return json.loads(output)
        except json.JSONDecodeError as exc:
            raise OverleafCommandError(f"Invalid JSON from overleaf-cli: {output[:200]}") from exc

    def login_cookie(self, cookie: str) -> dict[str, Any]:
        """Authenticate headless overleaf-cli using an overleaf_session2 cookie."""
        output = self._run(["login", "--cookie", cookie])
        try:
            parsed = json.loads(output)
            return dict(parsed) if isinstance(parsed, dict) else {"status": "ok", "data": parsed}
        except json.JSONDecodeError:
            return {"status": "ok", "output": output}

    def list_projects(self) -> list[dict[str, Any]]:
        """List Overleaf projects accessible by the current session."""
        data = self._parse_json(self._run(["projects"]))
        if isinstance(data, dict):
            return list(data.get("projects", []))
        return list(data)

    def check_session(self) -> bool:
        """Return True if the current Overleaf session is valid, False if expired."""
        try:
            self.list_projects()
            return True
        except OverleafAuthError:
            return False

    def list_files(self, project_id: str) -> list[dict[str, Any]]:
        """List remote files in an Overleaf project."""
        data = self._parse_json(self._run(["files", project_id]))
        if isinstance(data, dict):
            return list(data.get("files", []))
        return list(data)

    def pull(self, project_id: str, dest_dir: Path) -> list[str]:
        """Download an Overleaf project archive and safely extract it into dest_dir."""
        dest_root = dest_dir.resolve()
        dest_root.mkdir(parents=True, exist_ok=True)
        extracted: list[str] = []

        with tempfile.TemporaryDirectory(prefix="leafgit_ol_") as tmpdir:
            zip_path = Path(tmpdir) / "project.zip"
            self._run(["zip", project_id, "-o", str(zip_path)])

            with zipfile.ZipFile(zip_path, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel_parts = Path(info.filename).parts
                    if rel_parts and rel_parts[0] in {".git", ".leafgit"}:
                        continue
                    target = (dest_root / info.filename).resolve()
                    if not target.is_relative_to(dest_root):
                        raise OverleafCommandError(f"Unsafe zip path detected: {info.filename}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(info.filename))
                    extracted.append(target.relative_to(dest_root).as_posix())

        return sorted(extracted)

    def _collect_local_files(self, src_root: Path, files: list[str] | None = None) -> list[Path]:
        if files is not None:
            return [src_root / rel for rel in files]
        collected: list[Path] = []
        for path in sorted(src_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(src_root)
            if any(part in IGNORED_DIRS for part in rel.parts):
                continue
            if path.name.endswith(".synctex.gz") or path.suffix.lower() in IGNORED_SUFFIXES:
                continue
            collected.append(path)
        return collected

    def push(self, project_id: str, src_dir: Path, files: list[str] | None = None) -> list[str]:
        """Push local LaTeX and asset files to an Overleaf project."""
        src_root = src_dir.resolve()
        remote_files = self.list_files(project_id)
        remote_paths = {
            str(item.get("path", "")).lstrip("/") for item in remote_files if item.get("path")
        }

        pushed: list[str] = []
        for local_file in self._collect_local_files(src_root, files):
            rel_posix = local_file.relative_to(src_root).as_posix()
            if local_file.suffix.lower() in TEXT_SUFFIXES:
                content = local_file.read_text(encoding="utf-8")
                if rel_posix not in remote_paths:
                    self._run(["create-doc", project_id, rel_posix])
                self._run(["edit", project_id, rel_posix, "--content", content])
            else:
                self._run(["upload", project_id, str(local_file)])
            pushed.append(rel_posix)

        return sorted(pushed)
