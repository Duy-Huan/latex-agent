"""Checks of the text being edited: where it is wrong, and how to put it right.

The editor sends its buffer, so problems show before anything is saved or compiled.
"""

from __future__ import annotations

import difflib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from leafgit import latex_tools

# Environments whose contents are not LaTeX
_VERBATIM = ("verbatim", "lstlisting", "minted", "comment", "Verbatim")
_VERBATIM_RE = re.compile(
    r"(\\begin\{(" + "|".join(_VERBATIM) + r")\*?\})(.*?)(\\end\{\2\*?\}|\Z)", re.S
)
_INLINE_VERB_RE = re.compile(r"\\(?:verb\*?|lstinline)(\W)(.*?)\1")
_COMMENT_RE = re.compile(r"(?<!\\)((?:\\\\)*)%.*")
_ENV_RE = re.compile(r"\\(begin|end)\s*\{([^{}]*)\}")
_REF_RE = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|pageref)\s*\{([^{}]*)\}")
_CITE_RE = re.compile(r"\\(?:no)?cite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]*)\}")
_LABEL_RE = re.compile(r"\\label\s*\{([^{}]*)\}")
_DEFINE_RE = re.compile(r"\\(?:re)?(?:new|provide)(?:command|environment)|\\def\b")

# chktex warnings that are matters of taste, or that the checks here report better (9, 10, 15-17:
# unmatched environments, groups and math)
_CHKTEX_OFF = (1, 3, 8, 9, 10, 12, 13, 15, 16, 17, 24, 26, 29, 31, 36, 37, 44)
MAX_PROBLEMS = 200

_EXPLANATIONS = (
    (
        r"Undefined control sequence",
        "Check the spelling, or load the package that defines it (\\usepackage{...}).",
    ),
    (
        r"Missing \$ inserted",
        "Math outside math mode: wrap it in $...$, or write \\_ for an underscore in text.",
    ),
    (
        r"Missing [{}] inserted",
        "A brace is missing: count { and } on this line and the ones above.",
    ),
    (r"Too many \}'s|Extra \}", "Remove the extra }, or add the { it should close."),
    (
        r"File `[^']*' not found|file .* not found",
        "Add the missing file, fix its path, or install the TeX package that ships it.",
    ),
    (
        r"Environment .* undefined",
        "Check the environment name, or load the package that defines it.",
    ),
    (r"\\begin\{[^}]*\}.*ended by", "Close environments in the reverse order they were opened."),
    (
        r"Citation .* undefined",
        "Add the entry to your .bib file or fix the key, then compile again.",
    ),
    (r"Reference .* undefined", "Add a \\label with this name or fix the key, then compile again."),
    (
        r"Overfull \\[hv]box",
        "Too wide: rephrase, add \\- hyphenation points, or resize the figure or table.",
    ),
    (r"Underfull \\[hv]box", "The line is too empty: remove a forced line break or rephrase."),
    (
        r"Runaway argument|File ended while scanning",
        "An argument is never closed: look for a missing }.",
    ),
    (r"Double (sub|super)script", "Group the scripts: x_{a_b} instead of x_a_b."),
    (
        r"Misplaced alignment tab|Extra alignment tab",
        "Write \\& in text; in a table, check the number of columns.",
    ),
)


def explain(message: str) -> str:
    """A short hint for a compile or lint message, or ""."""
    for pattern, hint in _EXPLANATIONS:
        if re.search(pattern, message):
            return hint
    return ""


def _blank(match: str) -> str:
    return re.sub(r"[^\n]", " ", match)


def _code_only(text: str) -> str:
    """The text with comments and verbatim material blanked, line and column kept."""
    text = _VERBATIM_RE.sub(lambda m: m.group(1) + _blank(m.group(3)) + m.group(4), text)
    text = _INLINE_VERB_RE.sub(lambda m: _blank(m.group(0)), text)
    return _COMMENT_RE.sub(lambda m: m.group(1) + _blank(m.group(0)[len(m.group(1)) :]), text)


def _position(text: str, offset: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, offset) + 1
    return text.count("\n", 0, offset) + 1, offset - start + 1


def _problem(
    text: str,
    start: int,
    end: int,
    severity: str,
    message: str,
    suggestion: str = "",
    fix: tuple[int, int, str] | None = None,
) -> dict[str, Any]:
    """`fix` replaces the characters between two offsets of the buffer."""
    line, column = _position(text, start)
    end_line, end_column = _position(text, max(end, start))
    item: dict[str, Any] = {
        "line": line,
        "column": column,
        "end_line": end_line,
        "end_column": end_column,
        "severity": severity,
        "message": message,
        "suggestion": suggestion or explain(message),
        "fix": None,
    }
    if fix:
        from_line, from_column = _position(text, fix[0])
        to_line, to_column = _position(text, fix[1])
        item["fix"] = {
            "line": from_line,
            "column": from_column,
            "end_line": to_line,
            "end_column": to_column,
            "text": fix[2],
        }
    return item


def _braces(code: str) -> list[dict[str, Any]]:
    opened: list[int] = []
    found: list[dict[str, Any]] = []
    for match in re.finditer(r"\\.|[{}]", code, re.S):
        token = match.group(0)
        if token == "{":
            opened.append(match.start())
        elif token == "}":
            if opened:
                opened.pop()
            else:
                at = match.start()
                found.append(
                    _problem(
                        code,
                        at,
                        at + 1,
                        "error",
                        "} closes nothing.",
                        "Remove it or add the matching {.",
                        (at, at + 1, ""),
                    )
                )
    for at in opened:
        end = code.find("\n", at)
        end = len(code) if end < 0 else end
        found.append(
            _problem(
                code,
                at,
                at + 1,
                "error",
                "{ is never closed.",
                "Add } where the group should end.",
                (end, end, "}"),
            )
        )
    return found


def _environments(code: str) -> list[dict[str, Any]]:
    stack: list[re.Match[str]] = []
    found: list[dict[str, Any]] = []
    for match in _ENV_RE.finditer(code):
        kind, name = match.group(1), match.group(2)
        if kind == "begin":
            stack.append(match)
        elif stack and stack[-1].group(2) == name:
            stack.pop()
        elif any(opened.group(2) == name for opened in stack):
            # Something opened inside was left open: close it before this \end
            while stack[-1].group(2) != name:
                inner = stack.pop()
                closing = f"\\end{{{inner.group(2)}}}"
                found.append(
                    _problem(
                        code,
                        inner.start(),
                        inner.end(),
                        "error",
                        f"\\begin{{{inner.group(2)}}} is not closed before \\end{{{name}}}.",
                        f"Add {closing}.",
                        (match.start(), match.start(), closing + "\n"),
                    )
                )
            stack.pop()
        else:
            fix = None
            hint = f"Remove it, or add \\begin{{{name}}} before."
            if stack:
                expected = stack.pop().group(2)
                fix = (match.start(), match.end(), f"\\end{{{expected}}}")
                hint = f"Did you mean \\end{{{expected}}}?"
            found.append(
                _problem(
                    code,
                    match.start(),
                    match.end(),
                    "error",
                    f"\\end{{{name}}} has no matching \\begin.",
                    hint,
                    fix,
                )
            )
    for match in stack:
        name = match.group(2)
        closing = f"\\end{{{name}}}"
        at = len(code.rstrip())
        end_document = code.find("\\end{document}", match.end())
        if name != "document" and end_document >= 0:
            fix = (end_document, end_document, closing + "\n")
        else:
            fix = (at, at, "\n" + closing)
        found.append(
            _problem(
                code,
                match.start(),
                match.end(),
                "error",
                f"\\begin{{{name}}} is never closed.",
                f"Add {closing}.",
                fix,
            )
        )
    return found


def _dollars(code: str) -> list[dict[str, Any]]:
    """An unclosed $ within one paragraph (math cannot cross a blank line)."""
    found: list[dict[str, Any]] = []
    offset = 0
    for paragraph in re.split(r"(\n[ \t]*\n)", code):
        marks = [m for m in re.finditer(r"\\.|\$\$?", paragraph, re.S) if m.group(0)[0] == "$"]
        if len(marks) % 2:
            last = marks[-1]
            at = offset + last.start()
            end = paragraph.find("\n", last.end())
            end = offset + (len(paragraph) if end < 0 else end)
            found.append(
                _problem(
                    code,
                    at,
                    at + len(last.group(0)),
                    "error",
                    "Math mode opened with $ is never closed.",
                    "Add the closing $, or write \\$ for a dollar sign.",
                    (end, end, last.group(0)),
                )
            )
        offset += len(paragraph)
    return found


def _keys(
    code: str, pattern: re.Pattern[str], known: set[str], what: str, where: str
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in pattern.finditer(code):
        for part in re.finditer(r"[^,]+", match.group(1)):
            key = part.group(0).strip()
            if not key or key == "*" or "#" in key or key in known:
                continue
            at = match.start(1) + part.start() + part.group(0).index(key)
            close = difflib.get_close_matches(key, sorted(known), n=1, cutoff=0.6)
            hint = f"Did you mean {close[0]}?" if close else where
            fix = (at, at + len(key), close[0]) if close else None
            found.append(
                _problem(
                    code, at, at + len(key), "warning", f"{what} '{key}' is not defined.", hint, fix
                )
            )
    return found


def _chktex(text: str) -> list[dict[str, Any]]:
    """Style and syntax warnings of chktex, when TeX Live has it."""
    if shutil.which("chktex") is None:
        return []
    command = ["chktex", "-q", "-I0", "-f", "%l:%c:%d:%n:%m\n"]
    command += [f"-n{number}" for number in _CHKTEX_OFF]
    try:
        # An empty folder: a project's chktexrc must not change what runs
        with tempfile.TemporaryDirectory(prefix="lgit-lint-") as folder:
            proc = subprocess.run(
                command,
                input=text,
                cwd=folder,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        return []
    lines = text.split("\n")
    starts = [0]
    for row in lines:
        starts.append(starts[-1] + len(row) + 1)
    found: list[dict[str, Any]] = []
    for row in proc.stdout.splitlines():
        match = re.match(r"^(\d+):(\d+):(\d+):\d+:(.*)$", row)
        if not match:
            continue
        line, column, length = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if not 1 <= line <= len(lines):
            continue
        at = starts[line - 1] + max(column - 1, 0)
        found.append(_problem(text, at, at + max(length, 1), "info", match.group(4).strip()))
    return found


def lint(root: Path, main_tex: str, file: str, text: str) -> list[dict[str, Any]]:
    """Problems of `text`, the unsaved content of `file`, worst first within a line."""
    if not file.endswith((".tex", ".sty", ".cls")):
        return []
    code = _code_only(text.replace("\r\n", "\n"))
    found: list[dict[str, Any]] = []
    # A style or class file, or a file defining commands, opens groups it closes elsewhere
    if file.endswith(".tex") and not _DEFINE_RE.search(code):
        found += _environments(code)
        found += _dollars(code)
    found += _braces(code)

    keys = latex_tools.completions(root, main_tex)
    # The buffer wins over what is on disk for its own labels
    labels = {i["key"] for i in keys["labels"] if i["file"] != file}
    labels |= {m.group(1).strip() for m in _LABEL_RE.finditer(code)}
    found += _keys(code, _REF_RE, labels, "Label", "Add a \\label with this name.")
    cites = {i["key"] for i in keys["cites"]}
    if cites:  # no .bib in the project: the bibliography may be written by hand
        found += _keys(code, _CITE_RE, cites, "Citation key", "Add the entry to your .bib file.")

    reported = {p["line"] for p in found}
    found += [p for p in _chktex(code) if p["line"] not in reported]
    rank = {"error": 0, "warning": 1, "info": 2}
    found.sort(key=lambda p: (p["line"], rank[p["severity"]], p["column"]))
    return found[:MAX_PROBLEMS]
