"""Tests for global-skills/install-global-skills.sh and verify_global_skills.py."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GLOBAL_SKILLS_DIR = REPO_ROOT / "global-skills"
INSTALL_SCRIPT = GLOBAL_SKILLS_DIR / "install-global-skills.sh"
VERIFY_SCRIPT = GLOBAL_SKILLS_DIR / "verify_global_skills.py"

SKILLS: tuple[str, ...] = (
    "paper-workflow-orchestrator",
    "academic-prose-guard",
    "fact-and-citation-lock",
    "latex-figure-craft",
    "critical-peer-reviewer",
    "git-overleaf-release-guard",
)


def _isolated_env(home: Path, **overrides: str) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("CLAUDE_CONFIG_DIR", "HERMES_HOME", "LEAFGIT_GLOBAL_SKILLS_DIR"):
        env.pop(key, None)
    env["HOME"] = str(home)
    env.update(overrides)
    return env


def _run_install(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(INSTALL_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_verify(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_clean_install_and_verify_passes(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _isolated_env(home)

    install = _run_install(env)
    assert install.returncode == 0, install.stderr

    verify = _run_verify(env)
    assert verify.returncode == 0, verify.stdout + verify.stderr
    assert "FAIL " not in verify.stdout
    assert "0 failed" in verify.stdout

    global_dir = (home / ".agents" / "global-skills").resolve()
    agent_dirs = [
        home / ".claude" / "skills",
        home / ".gemini" / "config" / "skills",
        home / ".agents" / "skills",
        home / ".hermes" / "skills",
    ]
    for skill in SKILLS:
        installed = global_dir / skill / "SKILL.md"
        assert installed.is_file()
        assert not installed.is_symlink()
        for folder in agent_dirs:
            link = folder / skill
            assert link.is_symlink()
            assert os.path.isabs(os.readlink(link))
            assert link.resolve() == global_dir / skill


def test_second_install_is_noop(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _isolated_env(home)

    first = _run_install(env)
    assert first.returncode == 0, first.stderr

    global_dir = home / ".agents" / "global-skills"
    before_stats = {
        skill: (
            (global_dir / skill / "SKILL.md").stat().st_ino,
            (global_dir / skill / "SKILL.md").stat().st_mtime_ns,
        )
        for skill in SKILLS
    }

    second = _run_install(env)
    assert second.returncode == 0, second.stderr
    assert second.stdout == ""
    assert second.stderr == ""
    assert not (home / ".agents" / "global-skills-backup").exists()

    after_stats = {
        skill: (
            (global_dir / skill / "SKILL.md").stat().st_ino,
            (global_dir / skill / "SKILL.md").stat().st_mtime_ns,
        )
        for skill in SKILLS
    }
    assert after_stats == before_stats

    verify = _run_verify(env)
    assert verify.returncode == 0, verify.stdout + verify.stderr


def test_existing_user_folder_preserved_and_install_exits_1(tmp_path: Path) -> None:
    home = tmp_path / "home"
    user_skill_dir = home / ".agents" / "skills" / "academic-prose-guard"
    user_skill_dir.mkdir(parents=True)
    marker = user_skill_dir / "custom.txt"
    marker.write_text("keep my local skill", encoding="utf-8")

    env = _isolated_env(home)
    install = _run_install(env)
    assert install.returncode == 1
    assert user_skill_dir.is_dir()
    assert not user_skill_dir.is_symlink()
    assert marker.read_text(encoding="utf-8") == "keep my local skill"

    verify = _run_verify(env)
    assert verify.returncode == 1
    assert "FAIL symlink:agents:academic-prose-guard:" in verify.stdout


@pytest.mark.parametrize(
    "broken_content",
    [
        "---\nname: fact-and-citation-lock\ndescription: ok\nextra: nope\n---\nBody.\n",
        "---\nname: wrong-name\ndescription: ok\n---\nBody.\n",
        "---\nname: [unterminated\n---\nBody.\n",
        "---\nname: fact-and-citation-lock\ndescription: ok\n---\n   \n",
        f"---\nname: fact-and-citation-lock\ndescription: {'a' * 1025}\n---\nBody.\n",
    ],
)
def test_verify_fails_for_broken_frontmatter(tmp_path: Path, broken_content: str) -> None:
    src = tmp_path / "skills-src"
    for skill in SKILLS:
        shutil.copytree(GLOBAL_SKILLS_DIR / skill, src / skill)
    (src / "fact-and-citation-lock" / "SKILL.md").write_text(broken_content, encoding="utf-8")

    home = tmp_path / "home"
    home.mkdir()
    env = _isolated_env(home)

    verify = _run_verify(env, "--source", str(src), "--source-only")
    assert verify.returncode == 1
    assert "FAIL source:fact-and-citation-lock:" in verify.stdout


def test_verify_fails_for_missing_link(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _isolated_env(home)

    install = _run_install(env)
    assert install.returncode == 0, install.stderr

    missing_link = home / ".gemini" / "config" / "skills" / "latex-figure-craft"
    missing_link.unlink()

    verify = _run_verify(env)
    assert verify.returncode == 1
    assert "FAIL symlink:agy:latex-figure-craft:" in verify.stdout


def test_custom_env_dirs_install_and_verify(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    claude_cfg = tmp_path / "custom-claude"
    hermes_home = tmp_path / "custom-hermes"
    custom_global = tmp_path / "custom-global"
    env = _isolated_env(
        home,
        CLAUDE_CONFIG_DIR=str(claude_cfg),
        HERMES_HOME=str(hermes_home),
        LEAFGIT_GLOBAL_SKILLS_DIR=str(custom_global),
    )

    install = _run_install(env)
    assert install.returncode == 0, install.stderr

    verify = _run_verify(env)
    assert verify.returncode == 0, verify.stdout + verify.stderr
    assert "PASS symlink:claude:paper-workflow-orchestrator:" in verify.stdout
    assert "PASS symlink:claude-default:paper-workflow-orchestrator:" in verify.stdout
    assert "PASS symlink:hermes:paper-workflow-orchestrator:" in verify.stdout


def test_uninstall_takes_back_every_link_and_leaves_the_users_own(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    installer = str(Path(__file__).resolve().parents[1] / "global-skills/install-global-skills.sh")
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}
    other = {**env, "CLAUDE_CONFIG_DIR": str(tmp_path / "sandbox-claude")}
    own = home / ".agents/skills/mine"
    own.mkdir(parents=True)

    for variables in (other, env):  # installed from a sandbox, then from the plain account
        subprocess.run([installer], env=variables, check=True, capture_output=True)
    subprocess.run([installer, "--uninstall"], env=env, check=True, capture_output=True)

    assert not (home / ".agents/global-skills").exists()
    assert list((tmp_path / "sandbox-claude/skills").iterdir()) == []
    assert [p.name for p in own.parent.iterdir()] == ["mine"]
    subprocess.run([installer, "--uninstall"], env=env, check=True)  # nothing left: fine


@pytest.mark.parametrize("retired", ["fix", "ask"])
def test_install_removes_a_retired_skill_it_once_made(tmp_path: Path, retired: str) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = _isolated_env(home)
    assert _run_install(env).returncode == 0
    global_dir = (home / ".agents" / "global-skills").resolve()
    # What an older release left: a copy, links to it, and the list of the links it made
    old = global_dir / retired
    old.mkdir()
    (old / "SKILL.md").write_text(f"---\nname: {retired}\n---\n", encoding="utf-8")
    mine = home / ".claude" / "skills" / retired
    mine.symlink_to(old)
    foreign = home / ".gemini" / "config" / "skills" / retired  # the user's own, not ours
    foreign.mkdir()
    with (global_dir / ".links").open("a", encoding="utf-8") as links:
        links.write(f"{mine}\n{foreign}\n")

    install = _run_install(env)

    assert install.returncode == 0, install.stderr
    assert not old.exists() and not mine.is_symlink()
    assert foreign.is_dir()  # never touched
    assert str(mine) not in (global_dir / ".links").read_text(encoding="utf-8")
    assert "Removed link" in install.stdout
