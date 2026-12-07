"""TDD tests for leafgit.git_ops."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from leafgit.git_ops import GitError, GitManager


def test_is_repo_true_and_false(sample_git_repo: Path, tmp_path: Path) -> None:
    assert GitManager(sample_git_repo).is_repo() is True
    non_repo = tmp_path / "not_a_repo"
    non_repo.mkdir()
    assert GitManager(non_repo).is_repo() is False


def test_status_clean_and_dirty(sample_git_repo: Path) -> None:
    gm = GitManager(sample_git_repo)
    st = gm.status()
    assert st.branch == "main"
    assert st.clean is True
    assert st.modified == []
    assert st.untracked == []
    assert st.staged == []

    # Modify tracked file, add untracked file, stage a file
    (sample_git_repo / "main.tex").write_text("changed\n", encoding="utf-8")
    (sample_git_repo / "draft.tex").write_text("draft\n", encoding="utf-8")
    (sample_git_repo / "staged.tex").write_text("staged\n", encoding="utf-8")
    subprocess.run(["git", "add", "staged.tex"], cwd=sample_git_repo, check=True)

    st2 = gm.status()
    assert st2.clean is False
    assert "main.tex" in st2.modified
    assert "draft.tex" in st2.untracked
    assert "staged.tex" in st2.staged


def test_auto_backup_commits_only_when_dirty(sample_git_repo: Path) -> None:
    gm = GitManager(sample_git_repo)
    assert gm.auto_backup("pre-pull") is None

    (sample_git_repo / "main.tex").write_text("edited before pull\n", encoding="utf-8")
    sha = gm.auto_backup("pre-pull")
    assert sha is not None
    assert len(sha) >= 7
    assert gm.status().clean is True
    commits = gm.log(limit=2)
    assert "auto-backup (pre-pull)" in commits[0]["message"]


def test_commit_diff_branch_tag_and_log(sample_git_repo: Path) -> None:
    gm = GitManager(sample_git_repo)
    assert gm.commit("nothing to commit") is None

    (sample_git_repo / "main.tex").write_text("new line\n", encoding="utf-8")
    diff_text = gm.diff()
    assert "+new line" in diff_text
    assert "+new line" in gm.diff(file_path="main.tex")

    subprocess.run(["git", "add", "main.tex"], cwd=sample_git_repo, check=True)
    staged_diff = gm.diff(staged=True)
    assert "+new line" in staged_diff

    sha = gm.commit("Update main.tex", add_all=False)
    assert sha is not None

    # Create branch & tag
    assert gm.create_branch("feature/exp", checkout=True) == "feature/exp"
    assert gm.status().branch == "feature/exp"
    assert gm.create_branch("no-checkout", checkout=False) == "no-checkout"
    assert gm.status().branch == "feature/exp"

    assert gm.create_tag("v0.1.0", message="Submission v1") == "v0.1.0"
    assert gm.create_tag("v0.1.1") == "v0.1.1"

    history = gm.log(limit=5)
    assert len(history) == 2
    assert history[0]["message"] == "Update main.tex"


def test_push_and_pull_with_bare_remote(sample_git_repo: Path, tmp_path: Path) -> None:
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
    subprocess.run(
        ["git", "remote", "add", "origin", str(bare)],
        cwd=sample_git_repo,
        check=True,
        capture_output=True,
    )

    gm = GitManager(sample_git_repo)
    gm.create_tag("v1.0.0")
    gm.push(remote="origin", branch="main", tags=True)
    gm.push()  # uses current branch
    gm.pull(remote="origin", branch="main")
    gm.pull()


def test_git_error_on_invalid_command(tmp_path: Path) -> None:
    non_repo = tmp_path / "bad"
    non_repo.mkdir()
    gm = GitManager(non_repo)
    with pytest.raises(GitError):
        gm.status()


def test_git_tree_graph_branches_tags_and_worktree_status(sample_git_repo: Path) -> None:
    gm = GitManager(sample_git_repo)
    gm.create_tag("v0.1.0")
    gm.create_branch("feature/fig", checkout=True)
    (sample_git_repo / "fig.tex").write_text("% figure\n", encoding="utf-8")
    gm.commit("Add figure section")

    # Diverge on main and merge to produce graph connector lines
    subprocess.run(["git", "checkout", "main"], cwd=sample_git_repo, check=True)
    (sample_git_repo / "abstract.tex").write_text("% abstract\n", encoding="utf-8")
    gm.commit("Add abstract")
    subprocess.run(
        ["git", "merge", "--no-ff", "feature/fig", "-m", "Merge feature/fig"],
        cwd=sample_git_repo,
        check=True,
    )

    # Modify tracked, stage another, leave untracked
    (sample_git_repo / "main.tex").write_text("modified\n", encoding="utf-8")
    (sample_git_repo / "staged.tex").write_text("staged\n", encoding="utf-8")
    subprocess.run(["git", "add", "staged.tex"], cwd=sample_git_repo, check=True)
    (sample_git_repo / "notes.tex").write_text("untracked\n", encoding="utf-8")

    graph = gm.graph(limit=10)
    assert len(graph) == 4
    assert graph[0]["message"] == "Merge feature/fig"
    assert "HEAD -> main" in str(graph[0]["refs"])
    assert str(graph[0]["graph"]).startswith("*")
    assert len(graph[0]["parents"]) == 2

    bt = gm.branches_and_tags()
    assert bt["current_branch"] == "main"
    assert "main" in bt["branches"]
    assert "feature/fig" in bt["branches"]
    assert "v0.1.0" in bt["tags"]

    tree = gm.worktree_tree()
    by_path = {item["path"]: item["status"] for item in tree}
    assert by_path["main.tex"] == "modified"
    assert by_path["staged.tex"] == "staged"
    assert by_path["notes.tex"] == "untracked"
    assert by_path["refs.bib"] == "clean"
