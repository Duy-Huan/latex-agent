"""The agent evals (tests/evals/, run by coder_eval) stay in step with the product."""

from __future__ import annotations

from pathlib import Path

import yaml

from leafgit.mcp_server import MCP_TOOL_FUNCTIONS

EVALS = Path(__file__).parent / "evals"
SKILLS = Path(__file__).parents[1] / "global-skills"
TASKS = {path.stem: yaml.safe_load(path.read_text("utf-8")) for path in EVALS.glob("tasks/*.yaml")}


def test_every_task_is_named_after_its_file_and_can_fail() -> None:
    assert len(TASKS) >= 18
    for name, task in TASKS.items():
        assert task["task_id"] == name
        assert task["success_criteria"], name


def test_agent_tasks_cannot_use_the_account_connectors() -> None:
    """The eval agent is signed in as the developer: their connectors stay out of reach."""
    for name, task in TASKS.items():
        if task["agent"]["type"] != "claude-code":
            continue
        denied = set(task["agent"]["disallowed_tools"])
        assert {"mcp__claude-artifacts", "mcp__claude_ai_Claude_Docs", "Bash"} - denied <= (
            {"Bash"} if "skills" in task["tags"] else set()
        ), name
        assert task["agent"]["permission_mode"] != "bypassPermissions", name


def test_skills_and_tools_named_by_tasks_exist() -> None:
    for name, task in TASKS.items():
        for criterion in task["success_criteria"]:
            if skill := criterion.get("skill_name"):
                assert (SKILLS / skill / "SKILL.md").is_file(), (name, skill)
            tool = criterion.get("tool_name", "")
            if tool.startswith("mcp__leafgit__"):
                assert tool.removeprefix("mcp__leafgit__") in MCP_TOOL_FUNCTIONS, (name, tool)
