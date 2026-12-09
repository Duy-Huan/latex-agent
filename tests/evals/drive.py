"""One chat or selection turn through LeafGit's own code, with the real `claude`.

    python drive.py chat "/fix correct the typo"
    python drive.py select main.tex 7 7 "make this shorter"

Runs in the sandbox paper. The reply goes to .eval/reply.txt, so a task can grade it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from leafgit import agent_runner, chat_changes


def main() -> None:
    kind, *rest = sys.argv[1:]
    repo = Path.cwd()
    out = repo / ".eval"
    out.mkdir(exist_ok=True)
    if kind == "chat":
        mode, prompt = agent_runner.split_command(rest[0])
        before = chat_changes.snapshot(repo)
        reply = agent_runner.run_agent("claude", prompt, repo, mode=mode, timeout=280)
        if mode == "fix":
            change = chat_changes.record(repo, before)
            (out / "change.json").write_text(json.dumps(change, default=str), encoding="utf-8")
    else:
        name, first, last, instruction = rest
        lines = (repo / name).read_text(encoding="utf-8").splitlines()
        start, end = int(first), int(last)
        task = {
            "file_path": name,
            "start_line": start,
            "end_line": end,
            "original_latex": "\n".join(lines[start - 1 : end]),
            "readonly_context_before": "\n".join(lines[: start - 1]),
            "readonly_context_after": "\n".join(lines[end:]),
            "instruction": instruction,
        }
        reply = agent_runner.run_agent(
            "claude", agent_runner.edit_prompt(task), repo, mode="text", timeout=280
        )
        replacement, note = agent_runner.parse_edit_reply(reply)
        (out / "edit.json").write_text(
            json.dumps({"replacement": replacement, "note": note}), encoding="utf-8"
        )
    (out / "reply.txt").write_text(reply, encoding="utf-8")


if __name__ == "__main__":
    main()
