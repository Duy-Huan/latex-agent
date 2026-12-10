"""The user guide, by section: `lgit guide`, `/api/guide` and the Web UI's Help window.

One file, docs/USER_GUIDE.md; the package build copies it next to this module.
"""

from __future__ import annotations

import re
from pathlib import Path

_PACKAGED = Path(__file__).parent / "USER_GUIDE.md"
_SOURCE = Path(__file__).parent.parent / "docs" / "USER_GUIDE.md"


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def sections(path: Path | None = None) -> list[dict[str, str]]:
    """The introduction and every `## ` part; headings inside code blocks are not parts."""
    path = path or (_PACKAGED if _PACKAGED.is_file() else _SOURCE)
    if not path.is_file():
        return []
    found: list[tuple[str, list[str]]] = [("Introduction", [])]
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            found.append((line[3:].strip(), []))
        found[-1][1].append(line)
    return [
        {"id": slug(title), "title": title, "text": "\n".join(lines).strip()}
        for title, lines in found
        if "".join(lines).strip()
    ]


def find(topic: str, path: Path | None = None) -> list[dict[str, str]]:
    """The sections whose name holds every word of the topic; an exact name wins."""
    parts = sections(path)
    wanted = slug(topic)
    exact = [part for part in parts if part["id"] == wanted]
    words = wanted.split("-")
    return exact or [part for part in parts if wanted and all(w in part["id"] for w in words)]
