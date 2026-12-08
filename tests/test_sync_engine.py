"""TDD tests for leafgit.sync_engine (3-way merge, SHA-256 hash, AutoSyncDaemon)."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from leafgit.event_bus import EventBus
from leafgit.overleaf_wrapper import OverleafAuthError, OverleafClient
from leafgit.registry import ProjectRegistry
from leafgit.sync_engine import AutoSyncDaemon, SyncEngine, compute_file_hashes


def _completed(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["overleaf"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def test_compute_file_hashes_ignores_git_and_build_artifacts(sample_git_repo: Path) -> None:
    (sample_git_repo / "main.aux").write_text("aux", encoding="utf-8")
    (sample_git_repo / ".leafgit").mkdir()
    (sample_git_repo / ".leafgit" / "sync_state.json").write_text("{}", encoding="utf-8")

    hashes = compute_file_hashes(sample_git_repo)
    assert sorted(hashes.keys()) == ["main.tex", "refs.bib"]
    assert len(hashes["main.tex"]) == 64


def test_dry_run_plan_detects_changed_and_remote_diff(
    sample_git_repo: Path, config_dir: Path
) -> None:
    fake_ol = MagicMock(spec=OverleafClient)
    fake_ol.list_files.return_value = [
        {"id": "d1", "path": "main.tex"},
        {"id": "d2", "path": "remote_only.tex"},
    ]

    engine = SyncEngine(
        repo_path=sample_git_repo,
        overleaf_id="ol_123",
        project_name="paper1",
        overleaf_client=fake_ol,
        event_bus=EventBus(config_dir=config_dir),
    )
    plan = engine.dry_run_plan()
    assert "main.tex" in plan.to_push
    assert "refs.bib" in plan.to_push
    assert plan.only_remote == ["remote_only.tex"]

    # After saving state, unchanged main.tex is skipped; only missing refs.bib is pushed
    engine.save_sync_state(compute_file_hashes(sample_git_repo))
    plan2 = engine.dry_run_plan()
    assert plan2.to_push == ["refs.bib"]
    assert plan2.to_delete_remote == ["remote_only.tex"]


def test_three_way_sync_auto_merges_non_overlapping_edits(
    sample_git_repo: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Write multi-line main.tex so line 1 and line 10 can be edited independently
    initial_tex = (
        "\\documentclass{article}\n"
        "% line 2\n% line 3\n% line 4\n% line 5\n"
        "\\begin{document}\n"
        "Intro paragraph.\n"
        "% line 8\n% line 9\n% line 10\n"
        "Conclusion paragraph.\n"
        "\\end{document}\n"
    )
    (sample_git_repo / "main.tex").write_text(initial_tex, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=sample_git_repo, check=True)
    subprocess.run(["git", "commit", "-m", "Base manuscript"], cwd=sample_git_repo, check=True)

    # First sync establishes leafgit/overleaf-remote base branch
    overleaf_version = initial_tex.replace("Intro paragraph.", "Intro edited in Da Nang!")
    local_version = initial_tex.replace("Conclusion paragraph.", "Conclusion edited by AI Agent!")

    pushed_files: list[list[str] | None] = []

    def fake_pull(project_id: str, dest: Path, mirror: bool = True) -> list[str]:
        (dest / "main.tex").write_text(overleaf_version, encoding="utf-8")
        return ["main.tex", "refs.bib"]

    def fake_push(
        project_id: str,
        src: Path,
        files: list[str] | None = None,
        mirror: bool = True,
        **_: object,
    ) -> list[str]:
        pushed_files.append(files)
        return files or ["main.tex"]

    fake_ol = MagicMock(spec=OverleafClient)
    fake_ol.pull.side_effect = fake_pull
    fake_ol.push.side_effect = fake_push
    fake_ol.list_files.return_value = [
        {"id": "d1", "path": "main.tex"},
        {"id": "d2", "path": "refs.bib"},
    ]

    # Prime base branch on initial_tex first
    subprocess.run(
        ["git", "branch", "leafgit/overleaf-remote"],
        cwd=sample_git_repo,
        check=True,
    )
    # Now local main gets AI Agent edit on Conclusion
    (sample_git_repo / "main.tex").write_text(local_version, encoding="utf-8")

    engine = SyncEngine(
        repo_path=sample_git_repo,
        overleaf_id="ol_123",
        project_name="paper1",
        overleaf_client=fake_ol,
        event_bus=EventBus(config_dir=config_dir),
    )
    report = engine.sync_bidirectional(push_github=False)

    assert report.status == "synced"
    assert report.conflicts == []
    merged_text = (sample_git_repo / "main.tex").read_text(encoding="utf-8")
    # BOTH Da Nang Overleaf edit AND local AI Agent edit are preserved!
    assert "Intro edited in Da Nang!" in merged_text
    assert "Conclusion edited by AI Agent!" in merged_text
    assert len(pushed_files) == 1


def test_three_way_sync_detects_conflict_and_aborts_cleanly(
    sample_git_repo: Path, config_dir: Path
) -> None:
    subprocess.run(
        ["git", "branch", "leafgit/overleaf-remote"],
        cwd=sample_git_repo,
        check=True,
    )
    # Local edits the SAME line as Overleaf
    (sample_git_repo / "main.tex").write_text("LOCAL CONFLICT LINE\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=sample_git_repo, check=True)
    subprocess.run(["git", "commit", "-m", "Local edit"], cwd=sample_git_repo, check=True)

    def fake_pull(project_id: str, dest: Path, mirror: bool = True) -> list[str]:
        (dest / "main.tex").write_text("OVERLEAF CONFLICT LINE\n", encoding="utf-8")
        return ["main.tex", "refs.bib"]

    fake_ol = MagicMock(spec=OverleafClient)
    fake_ol.pull.side_effect = fake_pull
    fake_ol.list_files.return_value = [{"id": "d1", "path": "main.tex"}]

    engine = SyncEngine(
        repo_path=sample_git_repo,
        overleaf_id="ol_123",
        project_name="paper1",
        overleaf_client=fake_ol,
        event_bus=EventBus(config_dir=config_dir),
    )
    report = engine.sync_bidirectional(push_github=False)

    assert report.status == "conflict"
    assert "main.tex" in report.conflicts
    # Overleaf push must NOT be called when there is a conflict
    fake_ol.push.assert_not_called()
    # Repo stays cleanly on main (merge aborted)
    assert (sample_git_repo / "main.tex").read_text(encoding="utf-8") == "LOCAL CONFLICT LINE\n"


def test_three_way_sync_first_run_creates_remote_branch_and_pushes_github(
    sample_git_repo: Path, config_dir: Path, tmp_path: Path
) -> None:
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=sample_git_repo, check=True)

    def fake_pull(project_id: str, dest: Path, mirror: bool = True) -> list[str]:
        return ["main.tex", "refs.bib", "stale_remote.tex"]

    fake_ol = MagicMock(spec=OverleafClient)
    fake_ol.pull.side_effect = fake_pull
    fake_ol.push.return_value = []
    fake_ol.list_files.return_value = [
        {"id": "d1", "path": "main.tex"},
        {"id": "d2", "path": "refs.bib"},
        {"id": "d3", "path": "stale_remote.tex"},
    ]
    fake_ol._run.return_value = "{}"

    engine = SyncEngine(
        repo_path=sample_git_repo,
        overleaf_id="ol_123",
        project_name="paper1",
        overleaf_client=fake_ol,
        event_bus=EventBus(config_dir=config_dir),
    )
    # Seed state with current hashes so only stale_remote.tex gets deleted on Overleaf
    engine.save_sync_state(compute_file_hashes(sample_git_repo))
    report = engine.sync_bidirectional(push_github=True)
    assert report.status == "synced"
    assert report.deleted_remote == ["stale_remote.tex"]
    fake_ol._run.assert_called_once_with(["delete-doc", "ol_123", "d3"])


@pytest.mark.asyncio
async def test_auto_sync_daemon_lifecycle_and_auth_error(
    sample_git_repo: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg = ProjectRegistry(config_dir=config_dir)
    reg.add_project(name="paper1", local_path=sample_git_repo, overleaf_id="ol_123")

    fake_ol = MagicMock(spec=OverleafClient)
    fake_ol.pull.return_value = ["main.tex", "refs.bib"]
    fake_ol.push.return_value = ["main.tex"]
    fake_ol.list_files.return_value = [
        {"id": "d1", "path": "main.tex"},
        {"id": "d2", "path": "refs.bib"},
    ]

    bus = EventBus(config_dir=config_dir)
    daemon = AutoSyncDaemon(
        config_dir=config_dir,
        event_bus=bus,
        overleaf_client_factory=lambda: fake_ol,
    )

    assert daemon.status()["running"] is False
    report = daemon.run_once(push_github=False)
    assert report is not None
    assert report.status == "synced"

    # Auth error is caught and recorded cleanly
    fake_ol.pull.side_effect = OverleafAuthError("cookie expired")
    err_report = daemon.run_once(push_github=False)
    assert err_report is not None
    assert err_report.status == "auth_error"

    # Start & stop background loop
    daemon.start(interval_seconds=1, push_github=False)
    assert daemon.status()["running"] is True
    # Calling start again is idempotent
    daemon.start(interval_seconds=1, push_github=False)
    await asyncio.sleep(0.05)
    await daemon.stop()
    assert daemon.status()["running"] is False
    # Calling stop when already stopped is safe
    await daemon.stop()


def test_load_corrupt_sync_state_returns_empty(sample_git_repo: Path, config_dir: Path) -> None:
    state_dir = sample_git_repo / ".leafgit"
    state_dir.mkdir()
    (state_dir / "sync_state.json").write_text("corrupt-json", encoding="utf-8")
    engine = SyncEngine(
        repo_path=sample_git_repo,
        overleaf_id="ol_123",
        project_name="paper1",
        event_bus=EventBus(config_dir=config_dir),
    )
    assert engine.load_sync_state().file_hashes == {}


def test_daemon_run_once_without_active_project_returns_none(config_dir: Path) -> None:
    daemon = AutoSyncDaemon(config_dir=config_dir, event_bus=EventBus(config_dir=config_dir))
    assert daemon.run_once() is None


def test_agent_folder_never_goes_to_overleaf() -> None:
    from leafgit.overleaf_wrapper import is_ignored_path

    for path in (".agents/memory/HANDOFF.md", ".agents/issues/REV-001.md", "a/.agents/x.md"):
        assert is_ignored_path(path)
    assert not is_ignored_path("sections/agents.tex")
