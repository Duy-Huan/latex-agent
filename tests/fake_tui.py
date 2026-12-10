#!/usr/bin/env python3
"""A stand-in for the claude / agy / codex terminal UI: prints what the real ones show.

It draws the idle input box of the real CLI and answers `/remote-control` (or starts with it,
given `--remote-control`). `FAKE_TUI` in the environment picks what happens:
`refuse` (no Remote Control on this account), `exit` (an error, then the process ends),
`ask` (a question before anything else). With `-p` / `exec` it is the headless chat CLI.
"""

from __future__ import annotations

import json
import os
import sys
import tty

NAME = os.path.basename(sys.argv[0])
URL = {"agy": "https://antigravity.google/remote/FAKE123"}.get(
    NAME, "https://claude.ai/code/session_FAKE123"
)
PROMPTS = {
    "claude": "\x1b[39m❯\xa0\x1b[7m \x1b[0m",
    "codex": "\x1b[1m›\x1b[0m \x1b[2mAsk Codex to do anything\x1b[0m",
    "agy": "\x1b[94m>\x1b[39m",
}


def say(text: str) -> None:
    sys.stdout.write(text.replace("\n", "\r\n") + "\r\n")
    sys.stdout.flush()


def prompt(typed: str = "") -> None:
    sys.stdout.write("\r\x1b[2K" + (f"❯ {typed}" if typed else PROMPTS[NAME]))
    sys.stdout.flush()


def headless() -> None:
    if NAME == "codex":
        say(json.dumps({"type": "thread.started", "thread_id": "0000-fake-thread"}))
        item = {"type": "agent_message", "text": "Reply from fake codex"}
        say(json.dumps({"type": "item.completed", "item": item}))
    elif NAME == "agy":
        say(json.dumps({"response": "Reply from fake agy", "conversation_id": "fake-conv"}))
    else:
        say("Reply from fake claude")


def remote(mode: str) -> None:
    if mode == "refuse" and NAME == "agy":
        say("  ⎿  Remote control is not enabled for your account.")
    elif mode == "refuse":
        say("∷ /remote-control needs a Claude subscription. This session uses an API key.")
    else:
        say(f"/remote-control is active · Continue here, on your phone, or at {URL}")


def main() -> None:
    args = sys.argv[1:]
    if "-p" in args or args[:1] == ["exec"]:
        return headless()
    mode = os.environ.get("FAKE_TUI", "")
    if mode == "exit":
        say("Error: You must be logged in to use Remote Control.")
        sys.exit(1)
    tty.setraw(0)
    say(f"fake {NAME} {' '.join(args)}")
    if mode == "ask":
        say("Quick safety check: Is this a project you created or one you trust?\n❯ 1. Yes")
        os.read(0, 1)
    if "--remote-control" in args:
        remote(mode)
    prompt()
    typed = ""
    while data := os.read(0, 1024).decode(errors="replace"):
        for char in data:
            if char == "\x04":
                return
            if char == "\r":
                say("")
                if typed in ("/remote-control", "/rc"):
                    remote(mode)
                else:
                    say(f"ran {typed}")
                typed = ""
            elif char.isprintable():
                typed += char
        prompt(typed)


if __name__ == "__main__":
    main()
