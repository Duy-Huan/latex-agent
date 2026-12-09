"""Run one turn of the user's own claude / agy / codex CLI for the Web UI and return its reply."""

from __future__ import annotations

import contextlib
import json
import os
import re
import signal
import subprocess
import uuid
from pathlib import Path
from typing import Any

TIMEOUT = 300
_ALIASES = {"claude": "claude", "agy": "agy", "antigravity": "agy", "codex": "codex"}
_NO_CONVERSATION = "No conversation found"


class AgentError(Exception):
    """The CLI gave no reply; the message is shown to the user."""


def _env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "LEAFGIT_AUTH_TOKEN"}


def _run(argv: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    try:
        # Its own session and no stdin: the CLI cannot sit waiting for an answer.
        proc = subprocess.Popen(
            argv,
            cwd=str(cwd),
            env=_env(),
            text=True,
            errors="replace",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise AgentError(
            f"'{argv[0]}' is not on the server's PATH. Install it, then `lgit down; lgit up`."
        ) from exc
    except OSError as exc:
        raise AgentError(f"Could not start '{argv[0]}': {exc}") from exc
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)  # its helpers hold the pipes too
        proc.communicate()
        raise AgentError(f"'{argv[0]}' did not answer within {timeout} seconds.") from exc
    return proc.returncode, out.strip(), err.strip()


# What each CLI may do in a turn: "text" only answers, "ask" also reads the paper, "fix" also
# edits its files. None of them may run commands or use MCP servers. "" keeps the CLI's own setup.
_LIMITS: dict[str, dict[str, list[str]]] = {
    "claude": {
        "text": ["--tools", "", "--strict-mcp-config", "--no-session-persistence"],
        "ask": ["--tools", "Read,Grep,Glob", "--strict-mcp-config"],
        "fix": [
            "--tools",
            "Read,Grep,Glob,Edit,Write",
            "--permission-mode",
            "acceptEdits",
            "--strict-mcp-config",
        ],
    },
    "codex": {
        "text": ["--sandbox", "read-only"],
        "ask": ["--sandbox", "read-only"],
        "fix": ["--sandbox", "workspace-write"],
    },
    "agy": {
        "text": ["--sandbox"],
        "ask": ["--sandbox", "--mode", "plan"],
        "fix": ["--sandbox", "--mode", "accept-edits"],
    },
}

_PROMPTS = {
    "ask": (
        "The author of this LaTeX paper asks a question. Answer it. You can read the files "
        "but not change them; if a change is needed, describe it and suggest /fix.\n\n"
    ),
    "fix": (
        "The author of this LaTeX paper asks for a change. Edit the files to do it. Change only "
        "what the request needs, never invent numbers or citations, and do not touch "
        ".agents/issues/. Then say briefly what you changed.\n\n"
    ),
}


# The CLIs' interactive commands. A chat runs the CLI without a terminal (`claude -p`), where
# these do nothing and the model only answers "not installed"; they belong in the CLI Terminal.
TERMINAL_COMMANDS = frozenset(
    {
        "/leafgit-remote",
        "/remote-control",
        "/compact",
        "/model",
        "/cost",
        "/status",
        "/clear",
        "/memory",
        "/review",
        "/mcp",
        "/help",
        "/plan",
        "/approvals",
        "/diff",
    }
)


def split_command(message: str) -> tuple[str, str]:
    """(mode, prompt) of a chat message: `/fix` may edit, `/ask` and plain text may only read."""
    head, _, rest = message.strip().partition(" ")
    command, _, first_lines = head.partition("\n")
    if command.lower() in ("/ask", "/fix"):
        mode = command.lower()[1:]
        text = f"{first_lines} {rest}".strip()
        if not text:
            raise AgentError(f"Write what you want after /{mode}.")
        return mode, _PROMPTS[mode] + text
    if command.lower() in TERMINAL_COMMANDS:
        raise AgentError(
            f"{command.lower()} only works in a live terminal session, not in this chat. "
            "Open the CLI Terminal, start the agent there and type it. "
            "Here you can use /ask and /fix, or a plain question."
        )
    if message.startswith("/"):
        return "ask", message  # a skill or custom command of the CLI
    return "ask", _PROMPTS["ask"] + message


def _commands(
    provider: str, prompt: str, session_uid: str, model: str | None, mode: str
) -> list[list[str]]:
    """The command to try, and for a chat the one that starts its conversation."""
    pick = ["--model", model] if model and not model.startswith("-") else []
    limits = _LIMITS[provider].get(mode, [])
    if provider == "codex":
        return [["codex", "exec", *limits, *pick, "--", prompt]]
    if provider == "agy":
        # agy takes the prompt only as the value of -p.
        return [["agy", "-p", prompt, "--output-format", "json", *limits, *pick]]
    base = ["claude", "-p", *pick, *limits]
    tail = ["--", prompt]  # everything after "--" is read as prompt text
    if mode == "text":
        return [[*base, *tail]]
    try:
        sid = str(uuid.UUID(session_uid))  # LeafGit chat ids are UUIDs without dashes
    except ValueError:
        return [[*base, *tail]]
    return [[*base, "--resume", sid, *tail], [*base, "--session-id", sid, *tail]]


def run_agent(
    provider: str,
    prompt: str,
    cwd: Path,
    *,
    session_uid: str = "",
    model: str | None = None,
    mode: str = "",
    conversations: dict[str, str] | None = None,
    timeout: int = TIMEOUT,
) -> str:
    """One reply from the CLI. `conversations` keeps agy's own conversation id per chat."""
    name = _ALIASES.get(provider.strip().lower())
    if name is None:
        raise AgentError(f"Unknown agent: {provider!r}.")
    commands = _commands(name, prompt, session_uid, model, mode)
    known = (conversations or {}).get(session_uid, "")
    if name == "agy" and known:
        commands = [[*commands[0], "--conversation", known]]
    for argv in commands:
        code, out, err = _run(argv, cwd, timeout)
        if code == 0 or _NO_CONVERSATION not in out + err:
            break
    if code != 0:
        raise AgentError(f"{name} failed (exit {code}): {(err or out)[-1500:]}")
    if name == "agy":
        out = _agy_reply(out, session_uid, conversations)
    if not out:
        raise AgentError(f"{name} returned an empty reply. {err[-1500:]}".strip())
    return out


def _agy_reply(stdout: str, session_uid: str, conversations: dict[str, str] | None) -> str:
    try:
        data = json.loads(stdout)
        reply = str(data["response"]).strip()
    except (ValueError, KeyError, TypeError):
        return stdout
    conversation = str(data.get("conversation_id") or "")
    if conversations is not None and session_uid and conversation[:1] not in ("", "-"):
        conversations[session_uid] = conversation
    return reply


_EDIT_PROMPT = """You are editing one passage of a LaTeX paper.

Rules:
- Rewrite only the SELECTED lines. The context lines are read-only.
- Keep every LaTeX command, citation, label and number unless the instruction asks otherwise.
- Never invent results, numbers or references.
- Answer in exactly this form and nothing else:
<replacement>
the new text for the selected lines
</replacement>
<note>
one or two sentences on what changed, in the language of the instruction
</note>
- If the author only asks a question, leave out <replacement> and answer inside <note>.

<context_before>
{before}
</context_before>
<selected file="{file}" lines="{start}-{end}">
{selected}
</selected>
<context_after>
{after}
</context_after>
{history}
Instruction from the author:
{instruction}
"""


def edit_prompt(task: dict[str, Any]) -> str:
    """The prompt for a locked selection, with the earlier turns of its mini chat."""
    turns = []
    for turn in task.get("history") or []:
        turns.append(f"Author: {turn.get('instruction', '')}")
        if turn.get("proposed_latex") is not None:
            turns.append(f"Your proposal:\n{turn['proposed_latex']}")
        turns.append(f"Your note: {turn.get('explanation', '')}")
    history = ""
    if turns:
        history = "\nEarlier turns (refine your last proposal):\n" + "\n".join(turns) + "\n"
    return _EDIT_PROMPT.format(
        before=task.get("readonly_context_before", ""),
        file=task["file_path"],
        start=task["start_line"],
        end=task["end_line"],
        selected=task["original_latex"],
        after=task.get("readonly_context_after", ""),
        history=history,
        instruction=task["instruction"],
    )


def parse_edit_reply(reply: str) -> tuple[str | None, str]:
    """(replacement or None, note). A reply without the tags is only a note, never an edit."""
    found = re.search(r"<replacement>[ \t]*\n?(.*)</replacement>", reply, re.DOTALL)
    note = re.search(r"<note>(.*?)</note>", reply[found.end() if found else 0 :], re.DOTALL)
    if found is None:
        return None, (note.group(1) if note else reply).strip()
    return found.group(1).rstrip("\n"), note.group(1).strip() if note else ""
