"""Regressions for what QA of the installed 1.8.0 found."""

from __future__ import annotations

import subprocess
import warnings
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

import leafgit
from leafgit import mcp_server
from leafgit.bib_manager import PaperReader
from leafgit.compiler import parse_latex_log
from leafgit.notebooklm_bridge import NotebookLMBridge, NotebookLMError
from leafgit.overleaf_wrapper import OverleafAuthError, OverleafClient, source_files
from leafgit.registry import ProjectRegistry
from leafgit.repo_layout import init_layout

BIB = "@article{a2025,\n  title = {Some Paper},\n  year = {2025}\n}\n"


def test_signed_out_tools_point_at_settings_not_at_missing_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def signed_out(text: str) -> object:
        return lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", text)

    monkeypatch.setattr(subprocess, "run", signed_out('{"error":"Not authenticated. Run: x"}'))
    with pytest.raises(OverleafAuthError, match="Settings > Accounts"):
        OverleafClient().list_projects()
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/notebooklm")
    monkeypatch.setattr(subprocess, "run", signed_out('{"code": "AUTH_REQUIRED"}'))
    with pytest.raises(NotebookLMError, match="Settings > Accounts"):
        NotebookLMBridge(tmp_path).list_notebooks()


def test_a_failed_metadata_lookup_says_why_and_writes_nothing(
    sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bib = sample_git_repo / "refs.bib"
    bib.write_text(BIB, encoding="utf-8")
    reader = PaperReader(sample_git_repo, cache_dir=tmp_path / "cache")
    monkeypatch.setattr(httpx.Client, "get", MagicMock(return_value=httpx.Response(429)))
    assert "429" in reader.enrich_bib(bib)["failed"]["a2025"]
    assert "429" in reader.read_paper("a2025", bib)["error"]
    assert "not in refs.bib" in reader.read_paper("nobody", bib)["error"]
    assert not reader.knowledge_path.exists()
    monkeypatch.setattr(httpx.Client, "get", MagicMock(side_effect=httpx.ConnectError("offline")))
    assert "offline" in reader.enrich_bib(bib)["failed"]["a2025"]


@pytest.mark.parametrize("kind", ["paper", "thesis"])
def test_a_vietnamese_title_gets_the_vietnamese_font_encoding(
    sample_git_repo: Path, kind: str
) -> None:
    for tex in sample_git_repo.glob("*.tex"):
        tex.unlink()
    init_layout(sample_git_repo, title="Kiểm thử đồng bộ", kind=kind)  # type: ignore[arg-type]
    assert "\\usepackage[T5]{fontenc}" in (sample_git_repo / "main.tex").read_text("utf-8")


def test_compile_errors_about_vietnamese_letters_name_the_fix() -> None:
    log = "./main.tex:3: LaTeX Error: Unicode character ể (U+1EC3)\n"
    assert "[T5]{fontenc}" in parse_latex_log(log)[0][0].message
    other = "./main.tex:3: LaTeX Error: Unicode character α (U+03B1)\n"
    assert "T5" not in parse_latex_log(other)[0][0].message


def test_agents_can_list_the_source_files(config_dir: Path, sample_git_repo: Path) -> None:
    for rel in ("main.tex", "main.pdf", "main.xdv", "main.aux", "images/fig.pdf", ".leafgit/s"):
        target = sample_git_repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x", encoding="utf-8")
    found = source_files(sample_git_repo)
    assert {"main.tex", "images/fig.pdf"} <= set(found)
    assert not {"main.pdf", "main.xdv", "main.aux", ".leafgit/s"} & set(found)
    ProjectRegistry().add_project("p", sample_git_repo, "local_only")
    listed = mcp_server.list_project_files("p")
    assert [f["path"] for f in listed["files"]] == found
    assert "list_project_files" in mcp_server.MCP_TOOL_FUNCTIONS


def test_the_server_is_as_quiet_as_the_launcher() -> None:
    assert leafgit.__version__
    assert any(f[1] and f[1].match("x has an incomplete definition") for f in warnings.filters) or (
        "has an incomplete definition" in Path(leafgit.__file__).read_text("utf-8")
    )
