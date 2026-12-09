"""Random sequences of edits, commits and pushes: the counts and the remote must stay true."""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

import pytest

from leafgit.git_ops import GitError, GitManager


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return out.stdout.strip()


@pytest.mark.parametrize("seed", range(25))
def test_random_commit_push_sequences_keep_the_counts_true(
    sample_git_repo: Path, tmp_path: Path, seed: int
) -> None:
    rng = random.Random(seed)
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    gm = GitManager(sample_git_repo)
    has_origin = False
    names = [f"f{i}.tex" for i in range(4)]

    for step in range(30):
        action = rng.choice(["edit", "commit", "commit_some", "push", "origin", "noorigin"])
        if action == "edit":
            (sample_git_repo / rng.choice(names)).write_text(f"{seed}-{step}\n", encoding="utf-8")
        elif action == "commit":
            gm.commit(f"all {step}")
        elif action == "commit_some":
            pick = rng.sample(names, rng.randint(1, 3))
            existing = [n for n in pick if (sample_git_repo / n).exists()]
            if existing:
                before = set(gm.status().untracked) | set(gm.status().modified)
                gm.commit(f"some {step}", paths=existing)
                left = set(gm.status().untracked) | set(gm.status().modified)
                # Only the chosen files may leave the list of changes
                assert left >= before - set(existing)
        elif action == "origin" and not has_origin:
            _git(sample_git_repo, "remote", "add", "origin", str(bare))
            has_origin = True
        elif action == "noorigin" and has_origin:
            _git(sample_git_repo, "remote", "remove", "origin")
            has_origin = False
        elif action == "push":
            if has_origin:
                gm.publish()
                assert gm.remote_state()["ahead"] == 0
                assert _git(bare, "rev-parse", "main") == _git(sample_git_repo, "rev-parse", "HEAD")
            else:
                with pytest.raises(GitError, match="no 'origin'"):
                    gm.publish()

        state = gm.remote_state()
        assert state["remote"] is has_origin
        if has_origin:
            # "ahead" is what no remote branch holds: it can never be negative or above the log
            total = int(_git(sample_git_repo, "rev-list", "--count", "HEAD"))
            assert 0 <= int(str(state["ahead"])) <= total
