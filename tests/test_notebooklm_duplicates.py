"""A file the notebook already holds is not uploaded a second time."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from leafgit.cli import app
from leafgit.notebooklm_bridge import NotebookLMBridge, NotebookLMConfig


def test_material_already_in_the_notebook_is_adopted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    materials = tmp_path / ".paper_materials"
    (materials / "reviews").mkdir(parents=True)
    for rel in ("idea.md", "reviews/idea.md", "new.md"):
        (materials / rel).write_text("x", encoding="utf-8")
    bridge = NotebookLMBridge(tmp_path)
    bridge._save_config(NotebookLMConfig(notebook_id="nb"))
    uploaded: list[str] = []
    there = [{"id": "r1", "title": "idea.md", "type": "markdown"}]

    def cli(args: list[str], timeout: int = 60) -> str:
        if args[:2] == ["source", "list"]:
            return json.dumps({"sources": there})
        if args[:2] == ["source", "fulltext"]:
            return json.dumps({"content": "x"})
        uploaded.append(args[2])
        there.append({"id": f"n{len(there)}", "title": Path(args[2]).name, "type": "markdown"})
        return json.dumps({"source": {"id": there[-1]["id"]}})

    monkeypatch.setattr(bridge, "_run_cli", cli)
    first = bridge.sync_sources(sync_bib_urls=False, sync_materials=True)

    # One "idea.md" is there already; the second file of that name is a different one.
    assert sorted(Path(p).relative_to(materials).as_posix() for p in uploaded) == [
        "new.md",
        "reviews/idea.md",
    ]
    assert first["total_synced"] == 3
    uploaded.clear()
    assert bridge.sync_sources(sync_bib_urls=False, sync_materials=True)["added"] == []
    assert uploaded == []


@pytest.mark.parametrize(
    ("name", "remote", "uploaded_it", "by_name", "failed"),
    [
        ("notes.md", {"content": "Title\nsame words"}, False, False, False),
        ("notes.md", {"content": "something else"}, True, False, False),
        ("notes.md", {"unexpected": 1}, False, False, True),
        ("paper.pdf", None, False, True, False),
    ],
)
def test_a_source_of_the_same_name_is_compared(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    remote: dict[str, str] | None,
    uploaded_it: bool,
    by_name: bool,
    failed: bool,
) -> None:
    materials = tmp_path / ".paper_materials"
    materials.mkdir()
    (materials / name).write_text("# Title\n\nSame **words**", encoding="utf-8")
    bridge = NotebookLMBridge(tmp_path)
    bridge._save_config(NotebookLMConfig(notebook_id="nb"))
    uploaded: list[str] = []

    def cli(args: list[str], timeout: int = 60) -> str:
        if args[:2] == ["source", "list"]:
            return json.dumps({"sources": [{"id": "r1", "title": name, "type": "file"}]})
        if args[:2] == ["source", "fulltext"]:
            return json.dumps(remote)
        uploaded.append(args[2])
        return json.dumps({"source": {"id": "n1"}})

    monkeypatch.setattr(bridge, "_run_cli", cli)
    result = bridge.sync_sources(sync_bib_urls=False, sync_materials=True)

    assert bool(uploaded) == uploaded_it
    assert bool(result["matched_by_name"]) == by_name
    assert bool(result["errors"]) == failed


def test_cli_tells_what_was_not_uploaded(config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = {
        "direction": "both",
        "pulled": [],
        "added": [],
        "removed_remote": [],
        "errors": [{"source": "a.md", "error": "boom"}],
        "matched_by_name": ["paper.pdf"],
    }
    monkeypatch.setattr(NotebookLMBridge, "sync_sources", lambda self, **_: result)
    monkeypatch.setattr("leafgit.cli._get_project", lambda name: SimpleNamespace(path=config_dir))
    output = CliRunner().invoke(app, ["nlm", "sync"]).output
    assert "contents not compared): paper.pdf" in output and "a.md: boom" in output
