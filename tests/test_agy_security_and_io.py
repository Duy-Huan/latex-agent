"""Regression tests for security, I/O atomicity, and error handling across LeafGit modules."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from leafgit import model_pool
from leafgit.auth_manager import AuthManager
from leafgit.materials import MaterialsManager, atomic_write_bytes, atomic_write_text
from leafgit.model_pool import LiveModelPool, _parse_cli_models_output
from leafgit.orchestra import PaperOrchestra
from leafgit.overleaf_wrapper import OverleafClient, OverleafCommandError
from leafgit.reviews_manager import ReviewsManager
from leafgit.skills_manager import SkillsManager, create_and_compile_tikz_figure


def _completed(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["overleaf"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def test_atomic_write_permissions_and_cleanup_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret_file = tmp_path / "secret.json"
    atomic_write_text(secret_file, '{"ok": true}\n', mode=0o600)
    assert (secret_file.stat().st_mode & 0o777) == 0o600
    assert secret_file.read_text(encoding="utf-8") == '{"ok": true}\n'

    # Preserves existing mode when mode is omitted
    atomic_write_bytes(secret_file, b'{"ok": false}\n')
    assert (secret_file.stat().st_mode & 0o777) == 0o600

    # Failure during os.replace cleans up temp file and leaves original intact
    def fail_replace(src: Any, dst: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="disk full"):
        atomic_write_text(secret_file, "corrupt")
    assert secret_file.read_text(encoding="utf-8") == '{"ok": false}\n'
    assert not list(tmp_path.glob("*.tmp"))


def test_materials_security_same_file_and_corrupt_pdf(sample_git_repo: Path) -> None:
    mgr = MaterialsManager(sample_git_repo)
    mgr.ensure_structure()

    # Reject ".", null byte, and symlink escaping .paper_materials/02_experimental_logs
    with pytest.raises(ValueError, match="Unsafe filename"):
        mgr.import_text("experiment", ".", "bad")
    with pytest.raises(ValueError, match="Unsafe filename"):
        mgr.import_text("experiment", "bad\x00name.csv", "bad")

    outside = sample_git_repo.parent / "outside_secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = mgr.base_dir / "02_experimental_logs" / "escape.txt"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="Unsafe filename"):
        mgr.read_material("experiment", "escape.txt")

    # Missing source file in import_file raises FileNotFoundError
    with pytest.raises(FileNotFoundError, match="Source file not found"):
        mgr.import_file(sample_git_repo / "nonexistent.csv", kind="experiment")

    # Re-importing a file already in place avoids shutil.SameFileError
    existing = mgr.base_dir / "02_experimental_logs" / "metrics.csv"
    existing.write_text("a,b\n1,2\n", encoding="utf-8")
    reimported = mgr.import_file(existing, kind="experiment")
    assert reimported.name == "metrics.csv"

    # Corrupt PDF raises clean ValueError
    mgr.import_bytes("experiment", "broken.pdf", b"not-a-valid-pdf")
    with pytest.raises(ValueError, match="Failed to read PDF material"):
        mgr.read_material("experiment", "broken.pdf")


def test_overleaf_push_mirror_preserves_ignored_remote_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: push(mirror=True) must NOT delete remote .pdf figures or IGNORED_DIRS."""
    src = tmp_path / "repo"
    src.mkdir()
    (src / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (src / "images").mkdir()
    (src / "images" / "fig_arch.pdf").write_bytes(b"%PDF-1.4\n")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[1] == "files":
            return _completed(
                0,
                json.dumps(
                    [
                        {"id": "d_main", "path": "main.tex", "type": "doc"},
                        {"id": "d_fig", "path": "images/fig_arch.pdf", "type": "file"},
                        {"id": "d_synctex", "path": "main.synctex.gz", "type": "file"},
                        {"id": "d_ignored_dir", "path": ".leafgit/state.json", "type": "file"},
                        {"id": "d_stale", "path": "removed.tex", "type": "doc"},
                    ]
                ),
            )
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = OverleafClient()
    pushed = client.push("proj123", src, mirror=True)
    assert pushed == ["main.tex"]

    deleted_ids = [c[3] for c in calls if len(c) >= 4 and c[1] == "delete-doc"]
    assert deleted_ids == ["d_stale"]

    # check_parity also ignores remote .pdf / IGNORED_DIRS files so parity is consistent
    parity = client.check_parity("proj123", src)
    assert parity.matched == ["main.tex"]
    assert parity.only_remote == ["removed.tex"]


def test_overleaf_wrapper_security_redaction_and_error_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = OverleafClient()

    # Redact cookie in OverleafCommandError when stdout/stderr are empty
    monkeypatch.setattr(subprocess, "run", MagicMock(return_value=_completed(1, "", "")))
    with pytest.raises(OverleafCommandError) as exc_info:
        client.login_cookie("overleaf_session2=SUPER_SECRET_VALUE")
    assert "SUPER_SECRET_VALUE" not in str(exc_info.value)
    assert "<redacted>" in str(exc_info.value)

    # OSError from subprocess.run wrapped cleanly
    monkeypatch.setattr(subprocess, "run", MagicMock(side_effect=PermissionError("no exec")))
    with pytest.raises(OverleafCommandError, match="Failed to execute overleaf-cli"):
        client.list_projects()

    # Invalid project_id rejected before invoking subprocess
    with pytest.raises(ValueError, match="Invalid Overleaf project ID"):
        client.list_files("--help")

    # Non-list JSON payload raises OverleafCommandError instead of TypeError
    monkeypatch.setattr(subprocess, "run", MagicMock(return_value=_completed(0, "123")))
    with pytest.raises(OverleafCommandError, match="Unexpected JSON structure"):
        client.list_projects()

    # Pull: corrupt archive raises OverleafCommandError
    dest = tmp_path / "dest"
    dest.mkdir()

    def bad_zip_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        out_zip = Path(cmd[cmd.index("-o") + 1])
        out_zip.write_bytes(b"corrupt-not-a-zip")
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", bad_zip_run)
    with pytest.raises(OverleafCommandError, match="Invalid Overleaf archive"):
        client.pull("proj123", dest)

    # Pull: zip entry with symlink attribute rejected
    def symlink_zip_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        out_zip = Path(cmd[cmd.index("-o") + 1])
        with zipfile.ZipFile(out_zip, "w") as zf:
            zi = zipfile.ZipInfo("evil_link")
            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(zi, "/etc/passwd")
        return _completed(0, "{}")

    monkeypatch.setattr(subprocess, "run", symlink_zip_run)
    with pytest.raises(OverleafCommandError, match="Unsafe symlink in archive"):
        client.pull("proj123", dest)

    # Push: path traversal and missing file in files=[...], plus invalid UTF-8 text file
    src = tmp_path / "src"
    src.mkdir()
    (src / "bad_utf8.tex").write_bytes(b"\xff\xfe\\section{Lat1}")
    monkeypatch.setattr(subprocess, "run", MagicMock(return_value=_completed(0, "[]")))
    with pytest.raises(OverleafCommandError, match="Unsafe file path outside project"):
        client.push("proj123", src, files=["../../etc/passwd"])
    with pytest.raises(OverleafCommandError, match="Local file not found"):
        client.push("proj123", src, files=["does_not_exist.tex"])
    with pytest.raises(OverleafCommandError, match="not valid UTF-8"):
        client.push("proj123", src, files=["bad_utf8.tex"])


def test_auth_manager_scoping_control_chars_and_git_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg_dir = tmp_path / "cfg"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    mgr = AuthManager(config_dir=cfg_dir, home_dir=home_dir)

    # Control characters rejected on Overleaf cookie
    with pytest.raises(ValueError, match="Invalid control character"):
        mgr.save_overleaf_auth("cookie\r\nInject")

    # Seed legacy .git-credentials to verify 0600 permissions are preserved on cleanup
    git_creds = home_dir / ".git-credentials"
    git_creds.write_text("https://alice:ghp_1234567890abcd@github.com\n", encoding="utf-8")
    git_creds.chmod(0o600)

    # git config --global receives HOME=home_dir and -- separator; handles OSError gracefully
    git_set_calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        if cmd[:3] == ["gh", "api", "user"]:
            return _completed(0, json.dumps({"login": "alice", "id": 7, "name": "Alice"}))
        if cmd[:3] == ["gh", "auth", "setup-git"]:
            return _completed(0, "")
        if cmd[:3] == ["gh", "auth", "logout"]:
            return _completed(0, "")
        if cmd[:4] == ["git", "config", "--global", "--get"]:
            return _completed(1, "")
        if cmd[:3] == ["git", "config", "--global"]:
            git_set_calls.append((cmd, kwargs))
            if cmd[-2] == "user.email":
                raise FileNotFoundError("git missing")
            return _completed(0, "")
        raise AssertionError(f"Unexpected subprocess.run: {cmd}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert mgr.adopt_gh_login() == "alice"
    assert len(git_set_calls) == 2
    assert all(kw["env"]["HOME"] == str(home_dir.resolve()) for _, kw in git_set_calls)
    assert all("--" in cmd for cmd, _ in git_set_calls)
    assert (git_creds.stat().st_mode & 0o777) == 0o600
    assert git_creds.read_text(encoding="utf-8") == ""

    # clear_github_auth preserves 0600 permissions atomically
    git_creds.write_text("https://alice:old@github.com\nhttps://u:p@gitlab.com\n", encoding="utf-8")
    mgr.clear_github_auth()
    assert (git_creds.stat().st_mode & 0o777) == 0o600
    assert git_creds.read_text(encoding="utf-8") == "https://u:p@gitlab.com\n"


def test_orchestra_model_pool_reviews_and_skills_edge_cases(
    sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Orchestra: tampered checkpoint SHA rejected before git reset
    orch = PaperOrchestra(sample_git_repo)
    st = orch.status()
    st.last_good_checkpoint = "--merge"
    orch._save(st)
    with pytest.raises(ValueError, match="Invalid checkpoint SHA"):
        orch.record_review(verdict="degradation", feedback="bad", auto_rollback=True)

    # Model pool: null models falls back to data; unreadable ~/.config/agy/models.json falls back
    parsed = _parse_cli_models_output(
        json.dumps({"models": None, "data": [{"id": "agy-x", "tier": 1, "best_for": 2}]}),
        "agy",
        "agy_cli",
    )
    assert parsed[0]["tier"] == "1"
    assert parsed[0]["best_for"] == "2"

    monkeypatch.delenv("ANTIGRAVITY_MODELS_URL", raising=False)
    monkeypatch.setattr(model_pool.shutil, "which", lambda _cmd: None)
    monkeypatch.setattr(model_pool.Path, "home", lambda: tmp_path)
    cfg = tmp_path / ".config" / "agy" / "models.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("[]", encoding="utf-8")
    orig_read_text = Path.read_text

    def fail_agy_cfg(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == cfg:
            raise PermissionError("denied")
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_agy_cfg)
    pool = LiveModelPool()
    models, src = pool._fetch_antigravity()
    assert src == "offline_default"
    assert models

    # ReviewsManager: symlink escape, corrupt matrix JSON, non-dict row, rebuttal excluded from list
    rmgr = ReviewsManager(sample_git_repo)
    rmgr.reviews_dir.mkdir(parents=True, exist_ok=True)
    ext = tmp_path / "ext_review.md"
    ext.write_text("outside", encoding="utf-8")
    (rmgr.reviews_dir / "link.md").symlink_to(ext)
    with pytest.raises(ValueError, match="Unsafe review filename"):
        rmgr._safe_review_path("link.md")

    rmgr.save_review("r1.md", "1. Clarify table | formatting.\n")
    with pytest.raises(ValueError, match="must be a JSON object"):
        rmgr.apply_revision("r1.md", revision_matrix=["not-a-dict"])  # type: ignore[list-item]

    # Corrupt matrix JSON handled cleanly in get_matrix and update_item
    mpath = rmgr._matrix_path("r1.md")
    mpath.write_text("{corrupt", encoding="utf-8")
    assert rmgr.get_matrix("r1.md") == []
    with pytest.raises(ValueError, match="Corrupted review matrix"):
        rmgr.update_item("r1.md", "R1-C1", status="applied")

    mpath.write_text("[]", encoding="utf-8")
    assert rmgr.get_matrix("r1.md") == []
    with pytest.raises(ValueError, match="Corrupted review matrix"):
        rmgr.update_item("r1.md", "R1-C1", status="applied")

    # Export rebuttal letter does not pollute list_reviews() and escapes LaTeX underscores
    rmgr.parse_review_markdown("r1.md")
    exported = rmgr.export_rebuttal_letter()
    assert "rebuttal_response.md" not in [r["name"] for r in rmgr.list_reviews()]
    assert r"R1-C1" in exported["latex"]

    # SkillsManager & TikZ: symlink escape and leading-dash figure name rejected
    smgr = SkillsManager(sample_git_repo)
    smgr.skills_dir.mkdir(parents=True, exist_ok=True)
    (smgr.skills_dir / "esc.md").symlink_to(ext)
    with pytest.raises(ValueError, match="Unsafe skill name"):
        smgr.get_skill("esc")

    with pytest.raises(ValueError, match="Unsafe figure name"):
        create_and_compile_tikz_figure(sample_git_repo, "-shell-escape", r"\node{};")

    images_dir = sample_git_repo / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    (images_dir / "symfig.tex").symlink_to(ext)
    with pytest.raises(ValueError, match="Unsafe figure name"):
        create_and_compile_tikz_figure(sample_git_repo, "symfig", r"\node{};")
