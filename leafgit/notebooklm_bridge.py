"""NotebookLM (notebooklm-py) grounded research bridge with 1-to-1 repo binding & Q&A cache."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from leafgit.materials import MATERIALS_DIR_NAME

_URL_RE = re.compile(r"https?://[^\s{}\"<>]+")
_ARXIV_ID_RE = re.compile(r"eprint\s*=\s*[\{\"]([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)[\}\"]", re.I)
_DOI_RE = re.compile(r"doi\s*=\s*[\{\"](10\.[^\s\}\"]+)[\}\"]", re.I)
_CITATION_MARKER_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


class NotebookLMError(Exception):
    """Raised when notebooklm-py CLI is missing, unauthenticated, or fails."""


class NotebookLMConfig(BaseModel):
    """1-to-1 paper repository binding to a Google NotebookLM notebook."""

    notebook_id: str = ""
    notebook_title: str = ""
    notebook_url: str = ""
    cli_binary: str = "notebooklm"
    synced_sources: list[dict[str, str]] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class NotebookLMQueryResult(BaseModel):
    """Compact grounded answer + citations returned from NotebookLM or local Q&A cache."""

    question: str
    answer: str
    citations: list[str] = Field(default_factory=list)
    notebook_id: str
    backend: str = "notebooklm-py"
    cached: bool = False
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


def _normalize_question(q: str) -> str:
    return re.sub(r"\s+", " ", q.strip().lower())


def _extract_bib_urls(repo_path: Path) -> list[str]:
    """Extract unique arXiv, DOI, and HTTP reference URLs from all .bib files in repo."""
    urls: list[str] = []
    seen: set[str] = set()
    for bib_file in sorted(repo_path.glob("*.bib")):
        text = bib_file.read_text(encoding="utf-8", errors="replace")
        for m in _URL_RE.findall(text):
            clean = m.rstrip(".,;)")
            if clean not in seen:
                seen.add(clean)
                urls.append(clean)
        for arxiv_id in _ARXIV_ID_RE.findall(text):
            arxiv_url = f"https://arxiv.org/abs/{arxiv_id}"
            if arxiv_url not in seen:
                seen.add(arxiv_url)
                urls.append(arxiv_url)
        for doi in _DOI_RE.findall(text):
            doi_url = f"https://doi.org/{doi}"
            if doi_url not in seen:
                seen.add(doi_url)
                urls.append(doi_url)
    return urls


class NotebookLMBridge:
    """Connects a LeafGit paper repo 1-to-1 with a NotebookLM notebook via `notebooklm-py`."""

    def __init__(self, repo_path: Path, cli_binary: str = "notebooklm") -> None:
        self.repo_path = repo_path.resolve()
        self.cli_binary = cli_binary
        self.materials_dir = self.repo_path / MATERIALS_DIR_NAME
        self.config_path = self.materials_dir / "notebooklm_config.json"
        self.cache_path = self.materials_dir / "notebooklm_cache.json"
        self.notes_path = self.materials_dir / "notebooklm_studio_notes.json"

    def _load_notes(self) -> list[dict[str, str]]:
        if not self.notes_path.is_file():
            return []
        try:
            raw = json.loads(self.notes_path.read_text(encoding="utf-8"))
            return [item for item in raw if isinstance(item, dict)]
        except (json.JSONDecodeError, ValueError):
            return []

    def _save_notes(self, notes: list[dict[str, str]]) -> None:
        self.materials_dir.mkdir(parents=True, exist_ok=True)
        self.notes_path.write_text(json.dumps(notes[-50:], indent=2) + "\n", encoding="utf-8")

    def save_note(self, title: str, content: str, kind: str = "note") -> dict[str, str]:
        """Save a grounded Studio Note in .paper_materials/notebooklm_studio_notes.json."""
        import uuid

        clean_content = content.strip()
        if not clean_content:
            raise ValueError("Note content cannot be empty.")
        note = {
            "id": f"note_{uuid.uuid4().hex[:8]}",
            "title": title.strip() or "Studio Note",
            "content": clean_content,
            "kind": kind.strip() or "note",
            "created_at": datetime.now(UTC).isoformat(),
        }
        notes = self._load_notes()
        notes.append(note)
        self._save_notes(notes)
        return note

    def delete_note(self, note_id: str) -> bool:
        """Delete a Studio Note by ID."""
        notes = self._load_notes()
        kept = [n for n in notes if n.get("id") != note_id]
        if len(kept) == len(notes):
            return False
        self._save_notes(kept)
        return True

    def _load_config(self) -> NotebookLMConfig:
        if not self.config_path.is_file():
            return NotebookLMConfig(cli_binary=self.cli_binary)
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            return NotebookLMConfig(**raw)
        except (json.JSONDecodeError, ValueError):
            return NotebookLMConfig(cli_binary=self.cli_binary)

    def _save_config(self, cfg: NotebookLMConfig) -> None:
        self.materials_dir.mkdir(parents=True, exist_ok=True)
        cfg.updated_at = datetime.now(UTC).isoformat()
        self.config_path.write_text(json.dumps(cfg.model_dump(), indent=2) + "\n", encoding="utf-8")

    def _load_cache(self) -> list[NotebookLMQueryResult]:
        if not self.cache_path.is_file():
            return []
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return [NotebookLMQueryResult(**item) for item in raw if isinstance(item, dict)]
        except (json.JSONDecodeError, ValueError):
            return []

    def _save_cache(self, entries: list[NotebookLMQueryResult]) -> None:
        self.materials_dir.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps([e.model_dump() for e in entries[-100:]], indent=2) + "\n",
            encoding="utf-8",
        )

    def _cli_path(self) -> str | None:
        return shutil.which(self.cli_binary)

    def _run_cli(self, args: list[str], timeout: int = 60) -> str:
        bin_path = self._cli_path()
        if not bin_path:
            raise NotebookLMError(
                f"'{self.cli_binary}' CLI not found. Install via `pip install notebooklm-py` "
                "and run `notebooklm login`."
            )
        proc = subprocess.run(
            [bin_path, *args],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or f"{self.cli_binary} failed").strip()
            raise NotebookLMError(err)
        return proc.stdout.strip()

    def status(self) -> dict[str, Any]:
        """Return NotebookLM binding status, CLI availability, synced sources, cache & notes."""
        cfg = self._load_config()
        cache = self._load_cache()
        notes = self._load_notes()
        cli_path = self._cli_path()
        return {
            "bound": bool(cfg.notebook_id),
            "notebook_id": cfg.notebook_id,
            "notebook_title": cfg.notebook_title,
            "notebook_url": cfg.notebook_url,
            "backend": "notebooklm-py",
            "cli_installed": cli_path is not None,
            "cli_path": cli_path,
            "synced_source_count": len(cfg.synced_sources),
            "synced_sources": cfg.synced_sources,
            "cached_qa_count": len(cache),
            "recent_qa": [c.model_dump() for c in reversed(cache[-15:])],
            "studio_notes": list(reversed(notes)),
        }

    def bind_notebook(
        self,
        notebook_id: str,
        title: str = "",
        url: str = "",
    ) -> dict[str, Any]:
        """Bind this paper repository 1-to-1 to a Google NotebookLM notebook ID."""
        clean_id = notebook_id.strip()
        if not clean_id:
            raise ValueError("notebook_id cannot be empty.")
        cfg = self._load_config()
        cfg.notebook_id = clean_id
        cfg.notebook_title = title.strip() or cfg.notebook_title or f"Notebook {clean_id[:8]}"
        cfg.notebook_url = url.strip() or f"https://notebooklm.google.com/notebook/{clean_id}"
        self._save_config(cfg)
        return self.status()

    def sync_sources(
        self,
        sources: list[str] | None = None,
        sync_bib_urls: bool = True,
        sync_materials: bool = False,
    ) -> dict[str, Any]:
        """Push arXiv/DOI URLs from refs.bib and/or local files into the bound NotebookLM."""
        cfg = self._load_config()
        if not cfg.notebook_id:
            raise ValueError("No NotebookLM notebook bound. Call notebooklm_bind first.")

        candidates: list[str] = []
        if sources:
            candidates.extend([s.strip() for s in sources if s.strip()])
        if sync_bib_urls:
            candidates.extend(_extract_bib_urls(self.repo_path))
        if sync_materials and self.materials_dir.is_dir():
            for p in sorted(self.materials_dir.rglob("*")):
                if p.is_file() and p.suffix.lower() in {".pdf", ".md", ".txt", ".csv"}:
                    if p.name.startswith("notebooklm_"):
                        continue
                    candidates.append(str(p))

        already = {item["source"] for item in cfg.synced_sources}
        added: list[str] = []
        skipped: list[str] = []
        errors: list[dict[str, str]] = []

        for src in dict.fromkeys(candidates):
            if src in already:
                skipped.append(src)
                continue
            try:
                self._run_cli(["source", "add", src, "--notebook", cfg.notebook_id])
                cfg.synced_sources.append(
                    {"source": src, "synced_at": datetime.now(UTC).isoformat()}
                )
                already.add(src)
                added.append(src)
            except NotebookLMError as exc:
                errors.append({"source": src, "error": str(exc)})

        self._save_config(cfg)
        return {
            "notebook_id": cfg.notebook_id,
            "added": added,
            "skipped": skipped,
            "errors": errors,
            "total_synced": len(cfg.synced_sources),
        }

    def query(self, question: str, use_cache: bool = True) -> NotebookLMQueryResult:
        """Ask the bound NotebookLM notebook via `notebooklm ask --json` with local Q&A cache."""
        clean_q = question.strip()
        if not clean_q:
            raise ValueError("Question cannot be empty.")
        cfg = self._load_config()
        if not cfg.notebook_id:
            raise ValueError("No NotebookLM notebook bound. Call notebooklm_bind first.")

        norm_q = _normalize_question(clean_q)
        cache = self._load_cache()
        if use_cache:
            for item in reversed(cache):
                if (
                    item.notebook_id == cfg.notebook_id
                    and _normalize_question(item.question) == norm_q
                ):
                    return item.model_copy(update={"cached": True})

        raw_out = self._run_cli(["ask", clean_q, "--notebook", cfg.notebook_id, "--json"])
        answer = raw_out
        citations: list[str] = []
        try:
            parsed = json.loads(raw_out)
            if isinstance(parsed, dict):
                answer = str(parsed.get("answer") or parsed.get("response") or raw_out).strip()
                raw_cites = parsed.get("citations") or parsed.get("references") or []
                if isinstance(raw_cites, list):
                    citations = [
                        str(c.get("source") or c.get("title") or c)
                        if isinstance(c, dict)
                        else str(c)
                        for c in raw_cites
                    ]
        except json.JSONDecodeError:
            pass

        if not citations:
            citations = [f"[{m}]" for m in dict.fromkeys(_CITATION_MARKER_RE.findall(answer))]

        result = NotebookLMQueryResult(
            question=clean_q,
            answer=answer,
            citations=citations,
            notebook_id=cfg.notebook_id,
            backend="notebooklm-py",
            cached=False,
        )
        cache.append(result)
        self._save_cache(cache)
        return result
