"""Overleaf and NotebookLM are unofficial: without them, writing and saving must go on."""

from __future__ import annotations

import io
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import mcp_server
from leafgit.cli import app as cli_app
from leafgit.export import export_zip, local_references
from leafgit.git_ops import GitError
from leafgit.notebooklm_bridge import NotebookLMBridge
from leafgit.overleaf_wrapper import OverleafAuthError, OverleafClient
from leafgit.registry import ProjectRegistry
from leafgit.sync_engine import SyncEngine
from leafgit.web.app import create_app

runner = CliRunner()


def _write(root: Path, rel: str, text: str = "x") -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@pytest.fixture
def paper(config_dir: Path, sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _write(sample_git_repo, "main.tex", "\\includegraphics{images/plot.pdf}")
    _write(sample_git_repo, "images/plot.pdf")
    _write(sample_git_repo, "main.pdf")
    _write(sample_git_repo, "main.aux")
    _write(sample_git_repo, "others/data/raw.csv")
    _write(sample_git_repo, "secret.env")
    _write(sample_git_repo, ".gitignore", "secret.env\n")
    (sample_git_repo / "link.tex").symlink_to("/etc/hostname")
    ProjectRegistry().add_project("p", sample_git_repo, "local_only")
    monkeypatch.setattr(Path, "home", lambda: config_dir)
    return sample_git_repo


def test_the_zip_holds_what_overleaf_needs_and_nothing_private(paper: Path, tmp_path: Path) -> None:
    target = tmp_path / "out" / "p.zip"
    files = export_zip(paper, target)
    assert {"main.tex", "images/plot.pdf"} <= set(files)
    assert not {"main.pdf", "main.aux", "others/data/raw.csv", "secret.env"} & set(files)
    assert not {".gitignore", "link.tex"} & set(files)
    assert zipfile.ZipFile(target).namelist() == files
    with pytest.raises(ValueError, match="already exists"):
        export_zip(paper, target)
    with pytest.raises(ValueError, match="outside the paper"):
        export_zip(paper, paper / "p.zip")


def test_an_empty_paper_has_nothing_to_export(sample_git_repo: Path, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="nothing to export"):
        export_zip(empty, tmp_path / "e.zip")


def test_export_from_cli_mcp_and_web(paper: Path, config_dir: Path, tmp_path: Path) -> None:
    res = runner.invoke(cli_app, ["export-zip", "-o", str(tmp_path / "cli.zip")])
    assert res.exit_code == 0 and (tmp_path / "cli.zip").is_file()
    out = mcp_server.export_zip()
    assert Path(out["zip"]).parent == config_dir and "main.tex" in out["files"]
    (config_dir / "Downloads").mkdir()
    assert Path(mcp_server.export_zip()["zip"]).parent == config_dir / "Downloads"
    client = TestClient(create_app(config_dir), raise_server_exceptions=False)
    got = client.get("/api/export-zip")
    assert "main.tex" in zipfile.ZipFile(io.BytesIO(got.content)).namelist()
    for path in sorted(paper.rglob("*"), reverse=True):
        if ".git" not in path.parts and not path.is_dir():
            path.unlink()
    assert client.get("/api/export-zip").status_code == 400


def test_a_broken_overleaf_still_saves_to_github(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise OverleafAuthError("Overleaf is not signed in.")

    engine = SyncEngine(paper, "abc", "p", OverleafClient())
    monkeypatch.setattr(engine, "_pull_snapshot", broken)
    pushed: list[str] = []
    monkeypatch.setattr(engine, "_merge_github", lambda branch: None)
    monkeypatch.setattr(engine.git, "push", lambda branch=None: pushed.append(str(branch)))
    with pytest.raises(OverleafAuthError, match="pushed to GitHub.*export-zip"):
        engine.sync_bidirectional()
    assert pushed
    pushed.clear()
    with pytest.raises(OverleafAuthError, match="export-zip"):
        engine.sync_bidirectional(push_github=False)
    assert not pushed

    def refused(branch: str | None = None) -> None:
        raise GitError("remote rejected")

    monkeypatch.setattr(engine.git, "push", refused)
    with pytest.raises(
        OverleafAuthError, match="not signed in.*GitHub failed too: remote rejected"
    ):
        engine.sync_bidirectional()


def test_without_notebooklm_the_answer_quotes_the_repo(paper: Path) -> None:
    _write(
        paper,
        "refs.bib",
        "@article{a,\n title={Spectral unmixing}\n}\n@article{b,\n title={Other}\n}\n",
    )
    _write(paper, ".paper_materials/REFERENCES.md", "Notes on unmixing baselines.\n\nUnrelated.")
    text, files = local_references(paper, "What about unmixing?")
    assert "Spectral unmixing" in text and "Notes on unmixing" in text and "Other" not in text
    assert files == ["refs.bib", ".paper_materials/REFERENCES.md"]
    assert "Other" in local_references(paper, "zzzz")[0]  # no match: list everything
    reply = mcp_server.notebooklm_query("unmixing")
    assert reply["backend"] == "local-files" and reply["degraded"]
    assert "Spectral unmixing" in reply["answer"]
    res = runner.invoke(cli_app, ["nlm", "ask", "unmixing"])
    assert res.exit_code == 0 and "NotebookLM is unavailable" in res.output


def test_an_empty_repo_says_there_is_nothing_to_quote(tmp_path: Path) -> None:
    assert "no .bib file" in NotebookLMBridge(tmp_path).query("anything").answer


def test_missing_unofficial_tools_do_not_stop_local_work(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = subprocess.run

    def without_the_tools(cmd: list[str], *args: object, **kwargs: object) -> object:
        if Path(cmd[0]).name in {"overleaf", "notebooklm"}:
            raise FileNotFoundError(cmd[0])
        return real(cmd, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", without_the_tools)
    _write(paper, "notes.tex", "y")
    assert mcp_server.git_commit_and_push("save", push_remote=False)["commit"]
    assert "main.tex" in mcp_server.read_latex_file("main.tex")["path"]
    assert mcp_server.export_zip()["files"]
    assert mcp_server.notebooklm_query("anything")["backend"] == "local-files"
