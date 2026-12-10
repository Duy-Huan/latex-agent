"""The language a paper is written in: what agents are told, and the LaTeX packages for it."""

from __future__ import annotations

import re
from pathlib import Path

from leafgit.fsutil import atomic_write_bytes

LANGUAGES = {"en": "English", "vi": "Vietnamese"}

_SETUP_RE = re.compile(rb"(?m)^[^%\n]*(\{vietnam\}|\[[^\]\n]*vietnamese?[^\]\n]*\]\{babel\})")
_BABEL_RE = re.compile(rb"(?m)^[^%\n]*\{(babel|polyglossia)\}")
_CLASS_RE = re.compile(rb"(?m)^[^%\n]*\\documentclass[^\n]*\n")


def writing_rule(language: str) -> str:
    """What every agent that writes into the paper is told."""
    return (
        f"Language of this paper: {LANGUAGES.get(language, 'English')}. Write all text of the "
        "manuscript in that language, in academic style, unless the author asks otherwise. Keep "
        "LaTeX commands, citation keys, code and established technical terms as they are. This "
        "is about the document, not about the language you answer the author in."
    )


def has_vietnamese_setup(root: Path, main_tex: str) -> bool:
    path = root / main_tex
    return path.is_file() and bool(_SETUP_RE.search(path.read_bytes()))


def add_vietnamese_packages(root: Path, main_tex: str, engine: str) -> str:
    """Add the packages after \\documentclass; "" when done, else why the author has to."""
    path = root / main_tex
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        return f"There is no {main_tex} to add the packages to."
    data = path.read_bytes()
    if _SETUP_RE.search(data):
        return ""
    if _BABEL_RE.search(data):
        return f"{main_tex} already loads a language package: add 'vietnamese' to its options."
    found = _CLASS_RE.search(data)
    if not found:
        return f"{main_tex} has no \\documentclass line."
    # XeLaTeX and LuaLaTeX read Unicode fonts; only pdfLaTeX needs the T5 encoding.
    lines = [rb"\usepackage[vietnamese]{babel}"]
    if engine not in ("xelatex", "lualatex"):
        lines.insert(0, rb"\usepackage[T5]{fontenc}")
    newline = b"\r\n" if found[0].endswith(b"\r\n") else b"\n"
    added = b"".join(line + newline for line in lines)
    atomic_write_bytes(path, data[: found.end()] + added + data[found.end() :])
    return ""
