"""Raw materials manager using the .paper_materials/ layout (excluded from Overleaf sync)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

MATERIALS_DIR_NAME = ".paper_materials"

MaterialKind = Literal["idea", "experiment", "template", "guideline"]
SUPPORTED_KINDS = {"idea", "experiment", "template", "guideline"}


class MaterialItem(BaseModel):
    """Single imported raw material inside .paper_materials/."""

    kind: MaterialKind
    name: str
    rel_path: str
    size: int


class MaterialsManager:
    """Manages .paper_materials/ (Idea, Experimental Logs, Template, Conference Guideline)."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()
        self.base_dir = self.repo_path / MATERIALS_DIR_NAME

    def ensure_structure(self) -> Path:
        """Create the canonical .paper_materials/ folder structure if missing."""
        self.base_dir.mkdir(parents=True, exist_ok=True)
        (self.base_dir / "02_experimental_logs").mkdir(exist_ok=True)
        (self.base_dir / "03_latex_template").mkdir(exist_ok=True)
        idea_file = self.base_dir / "01_idea_summary.md"
        if not idea_file.exists():
            idea_file.write_text("# Idea Summary & Contributions\n", encoding="utf-8")
        guide_file = self.base_dir / "04_conference_guideline.md"
        if not guide_file.exists():
            guide_file.write_text(
                "# Conference Guideline\n- Page limit: 8 pages\n- Double-blind: true\n",
                encoding="utf-8",
            )
        return self.base_dir

    def _validate_kind(self, kind: str) -> MaterialKind:
        if kind not in SUPPORTED_KINDS:
            raise ValueError(f"Unsupported material kind: {kind}")
        return kind  # type: ignore[return-value]

    def _resolve_target(self, kind: str, filename: str) -> Path:
        valid_kind = self._validate_kind(kind)
        if "/" in filename or "\\" in filename or ".." in filename or not filename.strip():
            raise ValueError(f"Unsafe filename: {filename}")
        self.ensure_structure()
        if valid_kind == "idea":
            return self.base_dir / "01_idea_summary.md"
        if valid_kind == "guideline":
            return self.base_dir / "04_conference_guideline.md"
        if valid_kind == "experiment":
            return self.base_dir / "02_experimental_logs" / filename
        return self.base_dir / "03_latex_template" / filename

    def import_text(self, kind: str, filename: str, content: str) -> MaterialItem:
        """Save text content into the appropriate .paper_materials/ slot."""
        valid_kind = self._validate_kind(kind)
        target = self._resolve_target(valid_kind, filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return MaterialItem(
            kind=valid_kind,
            name=target.name,
            rel_path=target.relative_to(self.repo_path).as_posix(),
            size=target.stat().st_size,
        )

    def import_bytes(self, kind: str, filename: str, data: bytes) -> MaterialItem:
        """Save binary or uploaded file bytes into .paper_materials/."""
        valid_kind = self._validate_kind(kind)
        target = self._resolve_target(valid_kind, filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return MaterialItem(
            kind=valid_kind,
            name=target.name,
            rel_path=target.relative_to(self.repo_path).as_posix(),
            size=target.stat().st_size,
        )

    def import_file(self, src_path: Path, kind: str) -> MaterialItem:
        """Copy an existing local file into .paper_materials/."""
        valid_kind = self._validate_kind(kind)
        src = src_path.expanduser().resolve()
        target = self._resolve_target(valid_kind, src.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        return MaterialItem(
            kind=valid_kind,
            name=target.name,
            rel_path=target.relative_to(self.repo_path).as_posix(),
            size=target.stat().st_size,
        )

    def list_materials(self, kind: str | None = None) -> list[MaterialItem]:
        """List all raw materials (optionally filtered by kind)."""
        if kind is not None:
            self._validate_kind(kind)
        self.ensure_structure()
        items: list[MaterialItem] = []

        def _add(k: MaterialKind, p: Path) -> None:
            if p.is_file():
                items.append(
                    MaterialItem(
                        kind=k,
                        name=p.name,
                        rel_path=p.relative_to(self.repo_path).as_posix(),
                        size=p.stat().st_size,
                    )
                )

        if kind in (None, "idea"):
            _add("idea", self.base_dir / "01_idea_summary.md")
        if kind in (None, "experiment"):
            for p in sorted((self.base_dir / "02_experimental_logs").iterdir()):
                _add("experiment", p)
        if kind in (None, "template"):
            for p in sorted((self.base_dir / "03_latex_template").iterdir()):
                _add("template", p)
        if kind in (None, "guideline"):
            _add("guideline", self.base_dir / "04_conference_guideline.md")
        return items

    def read_material(self, kind: str, filename: str, max_chars: int = 12000) -> str:
        """Read text from a material file (extracts text via pypdf if .pdf)."""
        target = self._resolve_target(kind, filename)
        if not target.is_file():
            raise FileNotFoundError(f"Material not found: {kind}/{filename}")
        if target.suffix.lower() == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(target))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
            return extracted[:max_chars]
        return target.read_text(encoding="utf-8", errors="replace")[:max_chars]

    def delete_material(self, kind: str, filename: str) -> bool:
        """Delete a material file; returns True if deleted."""
        target = self._resolve_target(kind, filename)
        if not target.is_file():
            return False
        target.unlink()
        return True
