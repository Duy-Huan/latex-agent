"""TDD tests for leafgit.overleaf_wrapper."""

from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from leafgit.overleaf_wrapper import (
    OverleafAuthError,
    OverleafClient,
    OverleafCommandError,
    git_ignored,
)


def _completed(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["overleaf"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def test_login_cookie_success(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_run = MagicMock(return_value=_completed(0, json.dumps({"ok": True})))
    monkeypatch.setattr(subprocess, "run", mock_run)

    client = OverleafClient()
    result = client.login_cookie("overleaf_session2=abc123")
    assert result == {"ok": True}
    mock_run.assert_called_once()
    cmd = mock_run.call_args.args[0]
    assert cmd == ["overleaf", "login", "--cookie", "overleaf_session2=abc123"]


def test_login_cookie_non_json_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", MagicMock(return_value=_completed(0, "Logged in!")))
    client = OverleafClient()
    result = client.login_cookie("overleaf_session2=abc123")
    assert result == {"status": "ok", "output": "Logged in!"}


def test_list_projects_and_files(monkeypatch: pytest.MonkeyPatch) -> None:
    projects_payload = [{"id": "p1", "name": "Paper 1"}]
    files_payload = [{"id": "f1", "path": "main.tex", "type": "doc"}]

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[1] == "projects":
            return _completed(0, json.dumps(projects_payload))
        if cmd[1] == "files":
            return _completed(0, json.dumps(files_payload))
        if cmd[1] == "tree":
            return _completed(1, "", "Unknown command: tree")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    assert client.list_projects() == projects_payload
    assert client.list_files("p1") == files_payload
    assert client.check_session() is True


def test_list_projects_and_files_wrapped_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[1] == "projects":
            return _completed(0, json.dumps({"projects": [{"id": "p1"}]}))
        if cmd[1] == "files":
            return _completed(0, json.dumps({"files": [{"path": "main.tex"}]}))
        if cmd[1] == "tree":
            return _completed(1, "", "Unknown command: tree")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    assert client.list_projects() == [{"id": "p1"}]
    assert client.list_files("p1") == [{"path": "main.tex"}]


def test_auth_error_detection_and_check_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(return_value=_completed(1, "", "Error: 401 Unauthorized - session expired")),
    )
    client = OverleafClient()
    with pytest.raises(OverleafAuthError):
        client.list_projects()
    assert client.check_session() is False


def test_command_error_and_binary_missing_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    client = OverleafClient()

    monkeypatch.setattr(
        subprocess, "run", MagicMock(return_value=_completed(1, "", "Network failure"))
    )
    with pytest.raises(OverleafCommandError, match="Network failure"):
        client.list_projects()

    monkeypatch.setattr(subprocess, "run", MagicMock(side_effect=FileNotFoundError("overleaf")))
    with pytest.raises(OverleafCommandError, match="not found"):
        client.list_projects()

    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(side_effect=subprocess.TimeoutExpired(cmd="overleaf", timeout=10)),
    )
    with pytest.raises(OverleafCommandError, match="timed out"):
        client.list_projects()


def test_invalid_json_raises_command_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", MagicMock(return_value=_completed(0, "not-json")))
    client = OverleafClient()
    with pytest.raises(OverleafCommandError, match="Invalid JSON"):
        client.list_projects()


def test_pull_extracts_zip_and_preserves_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "repo"
    dest.mkdir()
    (dest / ".git").mkdir()
    (dest / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[Any]:
        if cmd[0] == "git":
            assert "check-ignore" in cmd
            return subprocess.CompletedProcess(args=cmd, returncode=1, stdout=b"", stderr=b"")
        assert cmd[1] == "zip"
        out_zip = Path(cmd[cmd.index("-o") + 1])
        with zipfile.ZipFile(out_zip, "w") as zf:
            zf.writestr("main.tex", "\\documentclass{article}\n")
            zf.writestr("sections/intro.tex", "\\section{Intro}\n")
            zf.writestr("sections/", "")
            zf.writestr(".git/HEAD", "malicious")
        return _completed(0, json.dumps({"ok": True}))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    extracted = client.pull("proj123", dest)
    assert sorted(extracted) == ["main.tex", "sections/intro.tex"]
    assert (dest / "main.tex").read_text(encoding="utf-8") == "\\documentclass{article}\n"
    assert (dest / "sections" / "intro.tex").read_text(encoding="utf-8") == "\\section{Intro}\n"
    assert (dest / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main\n"


def test_pull_rejects_zip_slip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "repo"
    dest.mkdir()

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        out_zip = Path(cmd[cmd.index("-o") + 1])
        with zipfile.ZipFile(out_zip, "w") as zf:
            zf.writestr("../escape.tex", "bad")
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    with pytest.raises(OverleafCommandError, match="Unsafe zip path"):
        client.pull("proj123", dest)


def test_push_edits_creates_and_uploads_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "repo"
    src.mkdir()
    (src / ".git").mkdir()
    (src / ".git" / "config").write_text("git", encoding="utf-8")
    (src / "main.tex").write_text("\\section{Updated}\n", encoding="utf-8")
    (src / "sections").mkdir()
    (src / "sections" / "new.tex").write_text("\\section{New}\n", encoding="utf-8")
    (src / "intro.tex").write_text("\\section{Intro}\n", encoding="utf-8")
    (src / "fig.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (src / "main.aux").write_text("ignored build artifact", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[1] == "files":
            return _completed(0, json.dumps([{"path": "main.tex", "type": "doc"}]))
        return _completed(0, json.dumps({"success": True}))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    pushed = client.push("proj123", src)

    assert sorted(pushed) == ["fig.png", "intro.tex", "main.tex"]
    # main.tex already exists -> edit directly
    assert any(c[:4] == ["overleaf", "edit", "proj123", "main.tex"] for c in calls)
    # intro.tex is a new text doc -> create-doc then edit
    assert any(c[:4] == ["overleaf", "create-doc", "proj123", "intro.tex"] for c in calls)
    assert any(c[:4] == ["overleaf", "edit", "proj123", "intro.tex"] for c in calls)
    # without `tree` the CLI gives no folder ids -> reported, not sent
    assert client.skipped == ["sections/new.tex"]
    assert not any("sections/new.tex" in c for c in calls)
    # fig.png is binary -> upload
    assert any(
        c[:3] == ["overleaf", "upload", "proj123"] and c[3].endswith("fig.png") for c in calls
    )


def test_push_specific_files_subset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "repo"
    src.mkdir()
    (src / "main.tex").write_text("hello", encoding="utf-8")
    (src / "other.tex").write_text("other", encoding="utf-8")

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[1] == "files":
            return _completed(0, json.dumps([{"path": "main.tex"}]))
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    pushed = client.push("proj123", src, files=["main.tex"])
    assert pushed == ["main.tex"]


def test_pull_mirror_deletes_stale_local_files_for_exact_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "repo"
    dest.mkdir()
    (dest / ".git").mkdir()
    (dest / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (dest / "stale.tex").write_text("old local file", encoding="utf-8")
    (dest / "obsolete_dir").mkdir()
    (dest / "obsolete_dir" / "old.tex").write_text("gone", encoding="utf-8")
    (dest / "main.pdf").write_bytes(b"%PDF-1.4")  # build artifact preserved

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[Any]:
        if cmd[0] == "git":
            assert "check-ignore" in cmd
            return subprocess.CompletedProcess(args=cmd, returncode=1, stdout=b"", stderr=b"")
        out_zip = Path(cmd[cmd.index("-o") + 1])
        with zipfile.ZipFile(out_zip, "w") as zf:
            zf.writestr("main.tex", "\\documentclass{article}\n")
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    extracted = client.pull("proj123", dest, mirror=True)
    assert extracted == ["main.tex"]
    assert not (dest / "stale.tex").exists()
    assert not (dest / "obsolete_dir").exists()
    assert (dest / ".git" / "HEAD").exists()
    assert (dest / "main.pdf").exists()


def test_push_mirror_deletes_stale_remote_files_for_exact_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "repo"
    src.mkdir()
    (src / "main.tex").write_text("hello", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[1] == "files":
            return _completed(
                0,
                json.dumps(
                    [
                        {"id": "d1", "path": "main.tex", "type": "doc"},
                        {"id": "d2", "path": "removed_locally.tex", "type": "doc"},
                    ]
                ),
            )
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    pushed = client.push("proj123", src, mirror=True)
    assert pushed == ["main.tex"]
    assert ["overleaf", "delete-doc", "proj123", "d2"] in calls


def test_check_parity_reports_in_sync_and_divergence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local = tmp_path / "repo"
    local.mkdir()
    (local / "main.tex").write_text("main", encoding="utf-8")
    (local / "local_only.tex").write_text("local", encoding="utf-8")

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return _completed(
            0,
            json.dumps(
                [
                    {"id": "d1", "path": "main.tex"},
                    {"id": "d2", "path": "remote_only.tex"},
                ]
            ),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    parity = client.check_parity("proj123", local)
    assert parity.in_sync is False
    assert parity.matched == ["main.tex"]
    assert parity.only_local == ["local_only.tex"]
    assert parity.only_remote == ["remote_only.tex"]


def test_git_ignored_tracks_untracked_vs_tracked_and_errors(
    sample_git_repo: Path, tmp_path: Path
) -> None:
    # Non-git directory and empty input return empty set without invoking git.
    plain = tmp_path / "plain"
    plain.mkdir()
    assert git_ignored(plain, [".env"]) == set()
    assert git_ignored(sample_git_repo, []) == set()

    (sample_git_repo / ".gitignore").write_text(".env\n*.secret\n", encoding="utf-8")
    (sample_git_repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (sample_git_repo / "tracked.secret").write_text("tracked\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "-f", "tracked.secret"], cwd=sample_git_repo, check=True, capture_output=True
    )

    ignored = git_ignored(
        sample_git_repo, [".env", "remote_only.secret", "tracked.secret", "main.tex"]
    )
    assert ignored == {".env", "remote_only.secret"}

    # Broken .git causes git check-ignore to exit > 1 and raise OverleafCommandError.
    broken = tmp_path / "broken_repo"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: /nonexistent/git/dir\n", encoding="utf-8")
    with pytest.raises(OverleafCommandError, match="git check-ignore failed"):
        git_ignored(broken, ["main.tex"])


def test_overleaf_client_push_and_pull_respect_git_ignored_and_tracked(
    sample_git_repo: Path,
) -> None:
    (sample_git_repo / ".gitignore").write_text("*.env\nscratch.txt\n", encoding="utf-8")
    (sample_git_repo / "local.env").write_text("LOCAL_ONLY=1\n", encoding="utf-8")
    (sample_git_repo / "scratch.txt").write_text("scratch\n", encoding="utf-8")
    (sample_git_repo / "tracked.env").write_text("TRACKED=1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "-f", "tracked.env"], cwd=sample_git_repo, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "track env"], cwd=sample_git_repo, check=True, capture_output=True
    )

    remote: dict[str, bytes] = {
        "main.tex": (sample_git_repo / "main.tex").read_bytes(),
        "remote.env": b"REMOTE_SECRET=1\n",
        "stale.tex": b"delete me\n",
    }
    client = OverleafClient()

    def fake_run(args: list[str], stdin: str | None = None) -> str:
        cmd = args[0]
        if cmd == "tree":
            entries = [{"path": p, "type": "doc", "id": f"id:{p}"} for p in remote]
            return json.dumps({"rootFolderId": "root", "entries": entries})
        if cmd == "edit":
            remote[args[2]] = str(stdin).encode("utf-8")
        if cmd == "zip":
            with zipfile.ZipFile(args[-1], "w") as zf:
                for name, data in remote.items():
                    zf.writestr(name, data)
        if cmd.startswith("delete-"):
            del remote[args[2].removeprefix("id:")]
        return "{}"

    client._run = fake_run  # type: ignore[method-assign]

    pushed = client.push("proj123", sample_git_repo, mirror=True)
    assert "tracked.env" in pushed
    assert "local.env" not in pushed
    assert "scratch.txt" not in pushed
    assert "local.env" not in remote
    assert "scratch.txt" not in remote
    assert remote["tracked.env"] == b"TRACKED=1\n"
    # Git-ignored remote file is NOT deleted by push(mirror=True), whereas stale.tex IS deleted.
    assert remote["remote.env"] == b"REMOTE_SECRET=1\n"
    assert "stale.tex" not in remote

    # pull(mirror=True) must NOT delete gitignored local files.
    client.pull("proj123", sample_git_repo, mirror=True)
    assert (sample_git_repo / "local.env").read_text(encoding="utf-8") == "LOCAL_ONLY=1\n"
    assert (sample_git_repo / "scratch.txt").read_text(encoding="utf-8") == "scratch\n"
