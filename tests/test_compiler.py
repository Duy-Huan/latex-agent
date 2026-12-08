"""TDD tests for leafgit.compiler."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from leafgit.compiler import LatexCompiler, parse_latex_log


def test_parse_latex_log_extracts_errors_and_warnings() -> None:
    sample_log = """
This is pdfTeX, Version 3.141592653
./main.tex:12: Undefined control sequence.
l.12 \\badmacro
! Missing $ inserted.
l.25 x_1
LaTeX Warning: Reference `fig:missing' on page 1 undefined on input line 30.
Package natbib Warning: Citation `unknown2025' on page 2 undefined on input line 42.
"""
    errors, warnings = parse_latex_log(sample_log)
    assert len(errors) == 2
    assert errors[0].file == "main.tex"
    assert errors[0].line == 12
    assert "Undefined control sequence" in errors[0].message
    assert errors[1].line == 25
    assert "Missing $ inserted" in errors[1].message

    assert len(warnings) == 2
    assert warnings[0].line == 30
    assert warnings[1].line == 42


def test_compile_success_with_latexmk_and_pdflatex(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}Hi\\end{document}")

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        (tmp_path / "main.pdf").write_bytes(b"%PDF-1.4\n%fake\n")
        return subprocess.CompletedProcess(
            args=cmd, returncode=0, stdout="Output written on main.pdf (1 page).", stderr=""
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    compiler = LatexCompiler()

    res_pdf = compiler.compile(tmp_path, main_tex="main.tex", engine="pdflatex")
    assert res_pdf.success is True
    assert res_pdf.pdf_path == str(tmp_path / "main.pdf")
    assert res_pdf.engine == "pdflatex"
    assert res_pdf.errors == []

    res_mk = compiler.compile(tmp_path, main_tex="main.tex", engine="latexmk")
    assert res_mk.success is True
    assert res_mk.engine == "latexmk"


def test_compile_failure_parses_log_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\\begin{document}\\oops\\end{document}"
    )

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        (tmp_path / "main.log").write_text(
            "./main.tex:1: Undefined control sequence.\n", encoding="utf-8"
        )
        return subprocess.CompletedProcess(
            args=cmd, returncode=1, stdout="", stderr="Compile failed"
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    compiler = LatexCompiler()
    res = compiler.compile(tmp_path, main_tex="main.tex", engine="xelatex")
    assert res.success is False
    assert res.pdf_path is None
    assert len(res.errors) == 1
    assert res.errors[0].line == 1


def test_compile_missing_tex_unsupported_engine_binary_missing_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    compiler = LatexCompiler()

    # Missing main.tex
    res_missing = compiler.compile(tmp_path, main_tex="missing.tex")
    assert res_missing.success is False
    assert "not found" in res_missing.errors[0].message

    (tmp_path / "main.tex").write_text("hi", encoding="utf-8")

    # Unsupported engine
    with pytest.raises(ValueError, match="Unsupported LaTeX engine"):
        compiler.compile(tmp_path, main_tex="main.tex", engine="unknown_engine")

    # Binary not installed
    monkeypatch.setattr(subprocess, "run", MagicMock(side_effect=FileNotFoundError("pdflatex")))
    res_bin = compiler.compile(tmp_path, main_tex="main.tex", engine="lualatex")
    assert res_bin.success is False
    assert "not installed" in res_bin.errors[0].message

    # Timeout
    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(side_effect=subprocess.TimeoutExpired(cmd="pdflatex", timeout=5)),
    )
    res_to = compiler.compile(tmp_path, main_tex="main.tex", engine="pdflatex", timeout=5)
    assert res_to.success is False
    assert "timed out" in res_to.errors[0].message


def test_parse_latex_log_reports_overfull_boxes() -> None:
    log = (
        "Overfull \\hbox (12.5pt too wide) in paragraph at lines 40--42\n"
        "Overfull \\vbox (3.0pt too high) has occurred while \\output is active []\n"
        "Overfull \\hbox (7.1pt too wide) detected at line 88\n"
        "Underfull \\hbox (badness 10000) in paragraph at lines 5--6\n"
    )
    errors, warnings = parse_latex_log(log)
    assert errors == []
    assert [w.line for w in warnings] == [40, None, 88]
    assert all(w.message.startswith("Overfull") for w in warnings)


def test_each_warning_is_reported_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A single engine pass prints to stdout what it also writes to the .log."""
    line = "LaTeX Warning: Reference `x' on page 1 undefined on input line 5."
    (tmp_path / "main.tex").write_text("x", encoding="utf-8")

    def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        (tmp_path / "main.log").write_text(line + "\n", encoding="utf-8")
        (tmp_path / "main.pdf").write_bytes(b"%PDF")
        return subprocess.CompletedProcess(cmd, 0, line + "\n", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = LatexCompiler().compile(project_dir=tmp_path, main_tex="main.tex", engine="pdflatex")
    assert [w.line for w in result.warnings] == [5]
