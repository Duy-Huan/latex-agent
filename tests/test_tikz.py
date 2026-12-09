"""TikZ blocks: detection, standalone rendering (TeX Live faked), and the two routes."""

from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit import tikz
from leafgit.web.app import create_app

DOC = (
    "\\documentclass{article}\n\\usepackage{tikz}\n\\usetikzlibrary{arrows.meta}\n"
    "% \\usetikzlibrary{ignored}\n\\begin{document}\n"
    "% \\begin{tikzpicture}\\end{tikzpicture}\n"
    "\\begin{tikzpicture}\n\\draw (0,0)--(1,1);\n\\end{tikzpicture}\n"
    "\\begin{tikzcd}A\\arrow[r]&B\\end{tikzcd}\n"
    "\\begin{tikzpicture}\\begin{axis}\\end{axis}\\end{tikzpicture}\n"
    "\\end{document}\n"
)


def test_find_blocks_skips_comments_and_names_kinds() -> None:
    blocks = tikz.find_blocks(DOC)
    assert [b["kind"] for b in blocks] == ["tikzpicture", "tikzcd", "pgfplots"]
    assert blocks[0]["line"] == 7
    assert DOC[blocks[1]["start"] : blocks[1]["end"]] == blocks[1]["code"]


def test_preamble_lines_keeps_only_library_lines() -> None:
    assert tikz.preamble_lines(DOC) == "\\usetikzlibrary{arrows.meta}"


def test_build_document_wraps_code() -> None:
    doc = tikz.build_document("X", "\\usetikzlibrary{a}")
    assert "{standalone}" in doc and "\\usetikzlibrary{a}" in doc and "\nX\n" in doc


def test_error_lines() -> None:
    log = "ok\n! Undefined control sequence.\nl.7 \\foo\nmore\n"
    assert tikz._error_lines(log) == ["! Undefined control sequence. l.7 \\foo"]
    assert tikz._error_lines("! Bad\n") == ["! Bad"]


def test_render_refuses_empty_and_huge() -> None:
    assert tikz.render("  ")["errors"] == ["Empty TikZ code"]
    assert tikz.render("x" * (tikz.MAX_CODE_CHARS + 1))["errors"] == ["TikZ code is too long"]


def test_render_without_tex_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tikz.shutil, "which", lambda name: None)
    assert "not installed" in tikz.render("x")["errors"][0]


class FakeTex:
    """Stands in for pdflatex and pdftoppm; records the commands and the work folder."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.calls: list[list[str]] = []
        self.folders: list[Path] = []

    def __call__(self, cmd: list[str], **kwargs: Any) -> Any:
        self.calls.append(cmd)
        assert kwargs.get("shell") is None and kwargs["stdin"] == subprocess.DEVNULL
        work = Path(kwargs["cwd"])
        self.folders.append(work)
        if cmd[0].endswith("pdflatex"):
            if self.mode == "timeout":
                raise subprocess.TimeoutExpired(cmd, 1)
            if self.mode == "error":
                (work / "block.log").write_text("! Missing $ inserted.\nl.9 x\n")
                return subprocess.CompletedProcess(cmd, 1, "", "")
            if self.mode == "error-nolog":
                return subprocess.CompletedProcess(cmd, 1, "stdout text", "")
            (work / "block.pdf").write_bytes(b"%PDF")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if self.mode != "no-png":
            (work / "out.png").write_bytes(b"PNGDATA")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeTex:
    tex = FakeTex()
    monkeypatch.setattr(tikz.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(tikz.subprocess, "run", tex)
    return tex


def test_render_success_cleans_up(fake: FakeTex) -> None:
    res = tikz.render("\\begin{tikzpicture}\\end{tikzpicture}", dpi=9999)
    assert res["success"] and base64.b64decode(res["png"]) == b"PNGDATA"
    assert (
        "-no-shell-escape" in fake.calls[0]
        and fake.calls[1][fake.calls[1].index("-r") + 1] == "300"
    )
    assert not fake.folders[0].exists()


@pytest.mark.parametrize(
    ("mode", "text"),
    [
        ("timeout", "timed out"),
        ("error", "Missing $"),
        ("error-nolog", "Compile failed"),
        ("no-png", "PNG conversion failed"),
    ],
)
def test_render_failures_report_and_clean_up(fake: FakeTex, mode: str, text: str) -> None:
    fake.mode = mode
    res = tikz.render("x")
    assert not res["success"] and text in res["errors"][0]
    assert not fake.folders[0].exists()


@pytest.mark.skipif(not shutil.which("pdflatex") or not shutil.which("pdftoppm"), reason="no TeX")
def test_render_real_tex_live() -> None:
    good = tikz.render("\\begin{tikzpicture}\\draw (0,0)--(1,1);\\end{tikzpicture}", dpi=50)
    assert good["success"]
    bad = tikz.render("\\begin{tikzpicture}\\undefinedmacro\\end{tikzpicture}")
    assert not bad["success"] and bad["errors"]


def test_routes(config_dir: Path, fake: FakeTex) -> None:
    client = TestClient(create_app(config_dir))
    blocks = client.post("/api/tikz/blocks", json={"text": DOC}).json()["blocks"]
    assert len(blocks) == 3
    res = client.post("/api/tikz/render", json={"code": "x", "text": DOC}).json()
    assert res["success"]
