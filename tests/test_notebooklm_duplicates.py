"""A file the notebook already holds is not uploaded a second time."""

import json
from pathlib import Path

import pytest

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
