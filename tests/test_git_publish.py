"""Commit and push: GitManager, `lgit git` and /api/git/push."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import cli
from leafgit.git_ops import GitError, GitManager, _redact
from leafgit.registry import ProjectRegistry
from leafgit.web.app import create_app

runner = CliRunner()


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return out.stdout.strip()


@pytest.fixture
def with_origin(sample_git_repo: Path, tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    _git(sample_git_repo, "remote", "add", "origin", str(bare))
    return sample_git_repo


def test_commit_only_the_chosen_paths(sample_git_repo: Path) -> None:
    (sample_git_repo / "a.tex").write_text("a\n", encoding="utf-8")
    (sample_git_repo / "b.tex").write_text("b\n", encoding="utf-8")
    gm = GitManager(sample_git_repo)
    assert gm.commit("only a", paths=["a.tex"])
    assert "b.tex" in gm.status().untracked
    assert "a.tex" not in gm.status().untracked
    # Nothing left in the chosen file: no empty commit
    assert gm.commit("again", paths=["a.tex"]) is None


def test_paths_are_literal_not_patterns(sample_git_repo: Path) -> None:
    (sample_git_repo / "a.tex").write_text("a\n", encoding="utf-8")
    with pytest.raises(GitError, match="did not match"):
        GitManager(sample_git_repo).commit("glob", paths=["*.tex"])


def test_remote_state_without_origin_and_with_it(with_origin: Path, sample_git_repo: Path) -> None:
    gm = GitManager(with_origin)
    state = gm.remote_state()
    assert state["remote"] is True and state["upstream"] == ""
    assert state["ahead"] == 1  # the first commit is on no remote branch yet
    gm.publish()
    state = gm.remote_state()
    assert (state["upstream"], state["ahead"], state["behind"]) == ("origin/main", 0, 0)
    (with_origin / "x.tex").write_text("x\n", encoding="utf-8")
    gm.commit("x")
    assert gm.remote_state()["ahead"] == 1


def test_remote_state_without_remote(sample_git_repo: Path) -> None:
    state = GitManager(sample_git_repo).remote_state()
    assert state["remote"] is False and state["ahead"] == 0


def test_remote_state_counts_commits_behind(with_origin: Path, tmp_path: Path) -> None:
    gm = GitManager(with_origin)
    gm.publish()
    other = tmp_path / "other"
    subprocess.run(
        [
            "git",
            "clone",
            "-q",
            "-b",
            "main",
            _git(with_origin, "remote", "get-url", "origin"),
            str(other),
        ],
        check=True,
    )
    _git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "up")
    _git(other, "push", "-q", "origin", "HEAD")
    _git(with_origin, "fetch", "-q")
    assert gm.remote_state()["behind"] == 1


def test_publish_refuses_detached_head_and_missing_origin(
    sample_git_repo: Path, with_origin: Path
) -> None:
    with pytest.raises(GitError, match="no 'origin'"):
        # a repo copy without a remote
        _git(with_origin, "remote", "remove", "origin")
        GitManager(with_origin).publish()
    _git(sample_git_repo, "checkout", "-q", "--detach")
    with pytest.raises(GitError, match="detached"):
        GitManager(sample_git_repo).publish()


def test_publish_failure_hides_credentials(sample_git_repo: Path) -> None:
    _git(sample_git_repo, "remote", "add", "origin", "https://user:secret@127.0.0.1:9/none.git")
    with pytest.raises(GitError) as err:
        GitManager(sample_git_repo).publish()
    assert "secret" not in str(err.value)
    assert "secret" not in _redact("fatal: https://user:secret@host/x.git")


@pytest.fixture
def project(config_dir: Path, with_origin: Path) -> Iterator[Path]:
    ProjectRegistry(config_dir).add_project("paper", with_origin, "ol123")
    yield with_origin


def test_cli_git_commit_and_push(project: Path) -> None:
    (project / "a.tex").write_text("a\n", encoding="utf-8")
    (project / "b.tex").write_text("b\n", encoding="utf-8")
    res = runner.invoke(cli.app, ["git", "commit", "a.tex", "-m", "only a"])
    assert res.exit_code == 0 and "Committed" in res.output
    assert "not on GitHub yet" in res.output
    assert "b.tex" in GitManager(project).status().untracked
    assert runner.invoke(cli.app, ["git", "commit", "-m", " "]).exit_code == 1
    res = runner.invoke(cli.app, ["git", "commit", "a.tex", "-m", "none"])
    assert "Nothing to commit" in res.output
    res = runner.invoke(cli.app, ["git", "commit", "-m", "rest", "--push"])
    assert res.exit_code == 0 and "Pushed" in res.output
    assert _git(project, "log", "origin/main", "-1", "--format=%s") == "rest"
    assert "not on GitHub" not in runner.invoke(cli.app, ["git", "commit", "-m", "n"]).output
    assert runner.invoke(cli.app, ["git", "push"]).exit_code == 0


def test_cli_git_push_errors_are_plain(project: Path) -> None:
    _git(project, "remote", "remove", "origin")
    res = runner.invoke(cli.app, ["git", "push"])
    assert res.exit_code == 1 and "no 'origin'" in res.output


def test_api_commit_and_push(config_dir: Path, project: Path) -> None:
    client = TestClient(create_app(config_dir))
    (project / "a.tex").write_text("a\n", encoding="utf-8")
    (project / "b.tex").write_text("b\n", encoding="utf-8")
    assert client.post("/api/git/commit", json={"message": " "}).status_code == 400
    assert client.post("/api/git/commit", json={"message": "m", "paths": []}).status_code == 400
    res = client.post("/api/git/commit", json={"message": "a", "paths": ["a.tex"]})
    assert res.json()["pushed"] is False
    assert client.get("/api/git/status").json()["remote"]["ahead"] == 2
    res = client.post("/api/git/commit", json={"message": "b", "push": True})
    assert res.json()["pushed"] is True and res.json()["push_error"] == ""
    assert client.get("/api/git/status").json()["remote"]["ahead"] == 0
    (project / "c.tex").write_text("c\n", encoding="utf-8")
    _git(project, "remote", "remove", "origin")
    res = client.post("/api/git/commit", json={"message": "c", "push": True}).json()
    assert res["commit"] and not res["pushed"] and "no 'origin'" in res["push_error"]
    bad = client.post("/api/git/push")
    assert bad.status_code == 400


def test_api_push_publishes(config_dir: Path, project: Path) -> None:
    client = TestClient(create_app(config_dir))
    res = client.post("/api/git/push")
    assert res.status_code == 200 and res.json()["branch"] == "main"


def test_cli_status_shows_the_github_distance(project: Path) -> None:
    res = runner.invoke(cli.app, ["status"])
    assert "GitHub: 1 to push, 0 to pull" in res.output
