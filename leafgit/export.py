"""Fallbacks that need no unofficial service: a zip for Overleaf, references from the repo."""

from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path

from leafgit.overleaf_wrapper import withheld_files
from leafgit.sync_engine import compute_file_hashes

REFERENCE_NOTES = (".paper_materials/REFERENCES.md", "materials/REFERENCES.md")
_MAX_CHARS = 6000


def default_zip_path(name: str) -> Path:
    downloads = Path.home() / "Downloads"
    folder = downloads if downloads.is_dir() else Path.home()
    return folder / f"{name}-{datetime.now():%Y%m%d-%H%M%S}.zip"


def export_zip(root: Path, dest: Path) -> list[str]:
    """Pack what Overleaf needs (sources and figures) into `dest`; return the packed paths.

    The selection is the one sync uses, so `others/`, build outputs and Git-ignored files
    (secrets) stay out; dotfiles and links that leave the repo are left out too.
    """
    root = root.resolve()
    held = withheld_files(root)
    files = [
        rel
        for rel in sorted(compute_file_hashes(root))
        if rel not in held
        and not any(part.startswith(".") for part in Path(rel).parts)
        and (root / rel).resolve().is_relative_to(root)
    ]
    if not files:
        raise ValueError("There is nothing to export in this paper.")
    dest = dest.expanduser().resolve()
    if dest.is_relative_to(root):
        raise ValueError("Write the zip outside the paper, or sync would send it to Overleaf.")
    if dest.exists():
        raise ValueError(f"{dest} already exists.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as bundle:
        for rel in files:
            bundle.write(root / rel, rel)
    return files


def local_references(root: Path, question: str) -> tuple[str, list[str]]:
    """Excerpts of the repo's .bib files and reference notes that mention the question's words.

    Return (text, files read). Without a match, everything is listed (up to a limit).
    """
    root = root.resolve()
    words = {w for w in re.findall(r"\w{4,}", question.lower())}
    blocks: list[str] = []
    read: list[str] = []
    sources = [(path, r"(?m)^(?=@)") for path in sorted(root.glob("*.bib"))]
    sources += [(root / rel, r"\n\s*\n") for rel in REFERENCE_NOTES]
    for path, separator in sources:
        if not path.is_file() or not path.resolve().is_relative_to(root):
            continue
        rel = path.relative_to(root).as_posix()
        read.append(rel)
        text = path.read_text(encoding="utf-8", errors="replace")
        blocks += [f"[{rel}]\n{b.strip()}" for b in re.split(separator, text) if b.strip()]
    scored = [(sum(w in block.lower() for w in words), block) for block in blocks]
    matching = [block for score, block in sorted(scored, key=lambda s: -s[0]) if score]
    return "\n\n".join(matching or blocks)[:_MAX_CHARS], read
