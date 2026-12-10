"""Checks of the text being edited (`leafgit.latex_lint`) and their front ends."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import cli, latex_lint
from leafgit.web.app import create_app

runner = CliRunner()


@pytest.fixture
def paper(tmp_path: Path) -> Path:
    root = tmp_path / "paper"
    root.mkdir()
    (root / "main.tex").write_text(
        "\\documentclass{article}\\begin{document}\n\\label{sec:intro}\n\\input{part}\n\\end{document}\n",
        encoding="utf-8",
    )
    (root / "part.tex").write_text("\\label{sec:part}\n", encoding="utf-8")
    (root / "refs.bib").write_text("@misc{smith2020, title={A}}\n", encoding="utf-8")
    return root


def _lint(root: Path, text: str, file: str = "main.tex") -> list[dict]:
    return latex_lint.lint(root, "main.tex", file, text)


def _apply(text: str, fix: dict) -> str:
    lines = text.split("\n")
    start = sum(len(x) + 1 for x in lines[: fix["line"] - 1]) + fix["column"] - 1
    end = sum(len(x) + 1 for x in lines[: fix["end_line"] - 1]) + fix["end_column"] - 1
    return text[:start] + fix["text"] + text[end:]


@pytest.fixture
def no_chktex(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(latex_lint.shutil, "which", lambda name: None)


@pytest.mark.usefixtures("no_chktex")
@pytest.mark.parametrize(
    ("text", "message", "fixed"),
    [
        ("a}\n", "} closes nothing.", "a\n"),
        ("\\emph{a\nb\n", "{ is never closed.", "\\emph{a}\nb\n"),
        ("\\textbf{a", "{ is never closed.", "\\textbf{a}"),
        (
            "\\begin{itemize}\n\\begin{center}\n\\end{itemize}\n",
            "\\begin{center} is not closed before \\end{itemize}.",
            "\\begin{itemize}\n\\begin{center}\n\\end{center}\n\\end{itemize}\n",
        ),
        (
            "\\begin{itemize}\n\\end{itemise}\n",
            "\\end{itemise} has no matching \\begin.",
            "\\begin{itemize}\n\\end{itemize}\n",
        ),
        (
            "\\begin{document}\n\\begin{center}\n\\end{document}\n",
            "\\begin{center} is not closed before \\end{document}.",
            "\\begin{document}\n\\begin{center}\n\\end{center}\n\\end{document}\n",
        ),
        (
            "\\begin{center}\nx\n",
            "\\begin{center} is never closed.",
            "\\begin{center}\nx\n\\end{center}\n",
        ),
        ("a $x+1\n\nb\n", "Math mode opened with $ is never closed.", "a $x+1$\n\nb\n"),
        ("$$x", "Math mode opened with $ is never closed.", "$$x$$"),
        (
            "\\label{sec:intro} \\ref{sec:intr}\n",
            "Label 'sec:intr' is not defined.",
            "\\label{sec:intro} \\ref{sec:intro}\n",
        ),
        (
            "\\cite{smith2020, smith202}\n",
            "Citation key 'smith202' is not defined.",
            "\\cite{smith2020, smith2020}\n",
        ),
    ],
)
def test_each_mistake_is_placed_and_has_a_working_fix(
    paper: Path, text: str, message: str, fixed: str
) -> None:
    [problem] = [p for p in _lint(paper, text) if p["message"] == message]
    assert problem["suggestion"]
    assert _apply(text, problem["fix"]) == fixed


@pytest.mark.usefixtures("no_chktex")
def test_unclosed_environment_before_end_document_and_a_stray_end(paper: Path) -> None:
    text = "\\begin{document}\n\\begin{center}\n\\end{quote}\n\\end{document}\n"
    messages = [p["message"] for p in _lint(paper, text)]
    assert "\\end{quote} has no matching \\begin." in messages
    [stray] = _lint(paper, "\\end{center}\n")
    assert stray["fix"] is None and stray["line"] == 1
    open_at_end = "\\begin{quote}\n\\begin{document}\n\\end{document}\n"
    [unclosed] = _lint(paper, open_at_end)
    assert _apply(open_at_end, unclosed["fix"]).startswith("\\begin{quote}")


@pytest.mark.usefixtures("no_chktex")
def test_what_is_not_a_mistake(paper: Path) -> None:
    clean = (
        "% { $ \\end{x}\n"
        "50\\% of \\{ \\$ \\\\% {\n"
        "\\verb|{$| and \\lstinline!}! \n"
        "\\begin{verbatim}\n{ $ \\end{x}\n\\end{verbatim}\n"
        "$a$ and $$b$$\n"
        "\\ref{sec:part} \\ref{here}\\label{here} \\cite[p.~1]{smith2020} \\nocite{*} \\ref{#1}\n"
    )
    assert _lint(paper, clean) == []
    # A class file or macro definitions open what they close elsewhere
    assert _lint(paper, "\\newcommand{\\x}{\\begin{center}$}\n") == []
    assert _lint(paper, "\\begin{center}$\n", "a.sty") == []
    assert _lint(paper, "{", "notes.md") == []
    # No .bib: citations cannot be judged
    (paper / "refs.bib").unlink()
    assert _lint(paper, "\\cite{whatever}\n") == []


def test_chktex_warnings_are_added_where_nothing_else_was_found(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(latex_lint.shutil, "which", lambda name: "/usr/bin/chktex")

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        out = "1:1:1:2:dup of an error\n2:3:2:2:Non-breaking space.\n9:1:1:2:past the end\nnoise\n"
        return subprocess.CompletedProcess(command, 0, out, "")

    monkeypatch.setattr(latex_lint.subprocess, "run", fake_run)
    found = _lint(paper, "}\nab cd\n")
    assert [(p["line"], p["severity"]) for p in found] == [(1, "error"), (2, "info")]
    assert found[1]["column"] == 3 and found[1]["end_column"] == 5

    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("no")

    monkeypatch.setattr(latex_lint.subprocess, "run", broken)
    assert _lint(paper, "ok\n") == []


@pytest.mark.skipif(shutil.which("chktex") is None, reason="chktex is not installed")
def test_real_chktex_reads_the_buffer(paper: Path) -> None:
    found = _lint(paper, "see Figure \\ref{sec:part}\n")
    assert any(p["severity"] == "info" and p["line"] == 1 for p in found)


def test_explain_knows_the_common_compile_errors() -> None:
    assert "package" in latex_lint.explain("Undefined control sequence.")
    assert latex_lint.explain("something else") == ""


def test_api_and_cli(config_dir: Path, paper: Path) -> None:
    client = TestClient(create_app(config_dir=config_dir))
    client.post("/api/projects", json={"name": "p", "local_path": str(paper)})
    res = client.post("/api/latex/lint", json={"file": "main.tex", "text": "a}\n"})
    assert res.json()["problems"][0]["line"] == 1

    assert runner.invoke(cli.app, ["latex", "lint"]).exit_code == 0
    (paper / "part.tex").write_text("\\begin{center}\n", encoding="utf-8")
    out = runner.invoke(cli.app, ["latex", "lint"])
    assert out.exit_code == 1 and "part.tex:1:1" in out.output
    assert runner.invoke(cli.app, ["latex", "lint", "main.tex"]).exit_code == 0
    gone = runner.invoke(cli.app, ["latex", "lint", "no.tex"])
    assert gone.exit_code == 1 and "File not found" in gone.output
