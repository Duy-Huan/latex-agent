"""100%-coverage tests for Pillar 1: Real-time minor-segment Git diff & per-hunk revert."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit.diff_hunks import _compute_word_tokens, compute_minor_hunks, revert_single_hunk
from leafgit.registry import ProjectRegistry
from leafgit.web.app import create_app


def _init_git_repo(tmp_path: Path, monkeypatch: Any) -> tuple[Path, Path]:
    cfg_dir = tmp_path / "cfg"
    repo_dir = tmp_path / "paper"
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "a@b.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo_dir, check=True)
    (repo_dir / "main.tex").write_text(
        "Line 1 original\nLine 2 original\nLine 3 original\nLine 4 to delete\nLine 5 keep\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo_dir, check=True, capture_output=True)
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    reg = ProjectRegistry(config_dir=cfg_dir)
    reg.add_project(name="icml", local_path=repo_dir, overleaf_id="ol_1")
    reg.set_active("icml")
    return cfg_dir, repo_dir


def test_word_tokens_and_minor_hunks_and_revert(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir, repo_dir = _init_git_repo(tmp_path, monkeypatch)

    # Word token opcodes: equal, replace, delete, insert
    toks = _compute_word_tokens("alpha beta gamma", "alpha delta")
    ops = [t.op for t in toks]
    assert "equal" in ops and "del" in ops and "ins" in ops
    toks_ins = _compute_word_tokens("hello", "hello world")
    assert any(t.op == "ins" for t in toks_ins)
    toks_del = _compute_word_tokens("hello world", "hello")
    assert any(t.op == "del" for t in toks_del)

    # Path escape & non-git repo & missing file handling
    with pytest.raises(ValueError, match="escapes"):
        compute_minor_hunks(repo_dir, "../escape.tex")
    with pytest.raises(ValueError, match="escapes"):
        revert_single_hunk(repo_dir, "../escape.tex", "h1")
    with pytest.raises(FileNotFoundError):
        revert_single_hunk(repo_dir, "missing.tex", "h1")

    plain_dir = tmp_path / "no_git"
    plain_dir.mkdir()
    assert compute_minor_hunks(plain_dir, "missing.tex")["hunk_count"] == 0
    assert compute_minor_hunks(plain_dir, "new.tex", live_content="hello\n")["hunk_count"] == 1

    # Untracked file in git repo
    (repo_dir / "untracked.tex").write_text("Brand new file\n", encoding="utf-8")
    untracked_diff = compute_minor_hunks(repo_dir, "untracked.tex")
    assert untracked_diff["hunk_count"] == 1
    assert untracked_diff["hunks"][0]["op"] == "insert"

    # Edit main.tex with replace, delete, and insert hunks
    (repo_dir / "main.tex").write_text(
        "Line 1 modified\nLine 2 modified\nLine 3 original\nLine 5 keep\nLine 6 inserted\n",
        encoding="utf-8",
    )
    diff = compute_minor_hunks(repo_dir, "main.tex")
    assert diff["hunk_count"] == 4
    ops_found = [h["op"] for h in diff["hunks"]]
    assert ops_found.count("replace") == 2
    assert "delete" in ops_found and "insert" in ops_found

    # Revert ONLY hunk 1 (Line 1 modified -> Line 1 original), Line 2 modified stays intact!
    h1_id = diff["hunks"][0]["hunk_id"]
    rev1 = revert_single_hunk(repo_dir, "main.tex", h1_id)
    assert "Line 1 original" in rev1["content"]
    assert "Line 2 modified" in rev1["content"]

    # Revert the delete hunk (restores Line 4 to delete)
    del_hunk = next(h for h in rev1["hunks"] if h["op"] == "delete")
    rev2 = revert_single_hunk(repo_dir, "main.tex", del_hunk["hunk_id"])
    assert "Line 4 to delete" in rev2["content"]

    # Multi-line replace uneven lengths (old > new and new > old)
    (repo_dir / "main.tex").write_text(
        "Line 1 changed\nLine 4 to delete\nLine 5 keep\n", encoding="utf-8"
    )
    uneven_del = compute_minor_hunks(repo_dir, "main.tex")
    assert any(h["op"] == "delete" for h in uneven_del["hunks"])

    (repo_dir / "main.tex").write_text(
        "Line 1 A\nLine 1 B\nLine 2 original\nLine 3 original\nLine 4 to delete\nLine 5 keep\n",
        encoding="utf-8",
    )
    uneven_ins = compute_minor_hunks(repo_dir, "main.tex")
    assert any(h["op"] == "insert" for h in uneven_ins["hunks"])

    # Missing hunk_id error
    with pytest.raises(KeyError):
        revert_single_hunk(repo_dir, "main.tex", "hunk_missing")

    # Web REST API /api/ide/diff and /api/ide/diff/revert-hunk
    client = TestClient(create_app(config_dir=cfg_dir))
    r_diff = client.get("/api/ide/diff", params={"path": "main.tex"})
    assert r_diff.status_code == 200 and r_diff.json()["hunk_count"] >= 1
    assert client.get("/api/ide/diff", params={"path": "../bad.tex"}).status_code == 400

    first_id = r_diff.json()["hunks"][0]["hunk_id"]
    r_rev = client.post("/api/ide/diff/revert-hunk", json={"path": "main.tex", "hunk_id": first_id})
    assert r_rev.status_code == 200
    assert (
        client.post(
            "/api/ide/diff/revert-hunk", json={"path": "main.tex", "hunk_id": "nope"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/ide/diff/revert-hunk", json={"path": "../bad.tex", "hunk_id": "x"}
        ).status_code
        == 400
    )
