"""A change that came from Overleaf is not sent back to it."""

from pathlib import Path
from unittest.mock import MagicMock

from leafgit.event_bus import EventBus
from leafgit.overleaf_wrapper import OverleafClient
from leafgit.sync_engine import SyncEngine


class FakeOverleaf:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.sent: list[list[str]] = []
        self.on_listing: dict[str, str] = {}  # edited there while the sync is running
        self.client = MagicMock(spec=OverleafClient)
        self.client.pull.side_effect = self.pull
        self.client.push.side_effect = self.push
        self.client.list_files.side_effect = self.listing
        self.client.stale = self.client.skipped = self.client.too_large = []

    def pull(self, project_id: str, dest: Path, mirror: bool = True) -> list[str]:
        for rel, text in self.files.items():
            (dest / rel).write_text(text, encoding="utf-8")
        return sorted(self.files)

    def push(self, project_id: str, src: Path, files: list[str], **_: object) -> list[str]:
        self.sent.append(files)
        for rel in files:
            self.files[rel] = (src / rel).read_text(encoding="utf-8")
        return files

    def listing(self, project_id: str) -> list[dict[str, str]]:
        self.files.update(self.on_listing)
        self.on_listing = {}
        return [{"id": rel, "path": rel} for rel in self.files]


def _synced(repo: Path, config_dir: Path) -> tuple[FakeOverleaf, SyncEngine]:
    there = {n: (repo / n).read_text(encoding="utf-8") for n in ("main.tex", "refs.bib")}
    overleaf = FakeOverleaf(there)
    engine = SyncEngine(repo, "ol_123", "p", overleaf.client, EventBus(config_dir=config_dir))
    engine.sync_bidirectional(push_github=False)
    overleaf.sent.clear()
    return overleaf, engine


def test_remote_edit_is_only_pulled(sample_git_repo: Path, config_dir: Path) -> None:
    overleaf, engine = _synced(sample_git_repo, config_dir)
    overleaf.files["main.tex"] += "% from Overleaf\n"

    report = engine.sync_bidirectional(push_github=False)

    assert report.status == "synced"
    assert report.pushed_files == [] and overleaf.sent == []
    assert "% from Overleaf" in (sample_git_repo / "main.tex").read_text(encoding="utf-8")


def test_edit_made_there_during_the_sync_is_merged(sample_git_repo: Path, config_dir: Path) -> None:
    overleaf, engine = _synced(sample_git_repo, config_dir)
    overleaf.files["main.tex"] += "% first\n"
    overleaf.on_listing = {"main.tex": overleaf.files["main.tex"] + "% second\n"}

    report = engine.sync_bidirectional(push_github=False)

    assert report.status == "synced" and overleaf.sent == []
    assert "% second" in (sample_git_repo / "main.tex").read_text(encoding="utf-8")
