"""Ghost-text suggestions while typing, and what the editor completes from the project."""

from __future__ import annotations

import json
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from leafgit import ai_suggest, latex_tools
from leafgit.ai_suggest import Suggester, clean, prompt_for
from leafgit.web.app import create_app

Fake = Callable[[str, str], Path]


@pytest.fixture
def fake_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fake:
    """Install a fake agent CLI; each run appends [argv, cwd, files in cwd] to <name>.log."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))

    def install(name: str, body: str) -> Path:
        log = tmp_path / f"{name}.log"
        script = bin_dir / name
        script.write_text(
            f"#!{sys.executable}\nimport json, os, sys, time\n"
            f"with open({str(log)!r}, 'a') as fp:\n"
            "    fp.write(json.dumps([sys.argv[1:], os.getcwd(), os.listdir()]) + '\\n')\n"
            f"{body}\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        return log

    return install


def _calls(log: Path) -> list[Any]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def test_only_a_window_around_the_cursor_is_sent() -> None:
    prompt = prompt_for("A" * 3000 + "end", "start" + "B" * 900)
    assert "A" * ai_suggest.MAX_BEFORE not in prompt and "end</before>" in prompt
    assert "<after>start" in prompt and "B" * ai_suggest.MAX_AFTER not in prompt


@pytest.mark.parametrize(
    ("reply", "before", "after", "shown"),
    [
        ("<insert> next words</insert>", "We show", "", " next words"),
        ("Sure! Here it is: next", "We show", "", ""),
        ("<insert></insert>", "We show", "", ""),
        ("<insert>  \n </insert>", "We show", "", ""),
        ("<insert>\nnew line</insert>", "done.\n", "", "new line"),
        ("<insert>We show that</insert>", "x\nWe show", "", " that"),
        ("<insert>abc}</insert>", "\\textbf{", "}", "abc"),
        ("<insert>abc</insert>", "x", "zzz", "abc"),
        ("<insert>a\r\nb\nc\nd\ne\nf\ng\nh</insert>", "", "", "a\nb\nc\nd\ne\nf"),
        ("<insert>" + "y" * 900 + "</insert>", "", "", "y" * ai_suggest.MAX_SUGGESTION),
    ],
)
def test_the_reply_is_cleaned(reply: str, before: str, after: str, shown: str) -> None:
    assert clean(reply, before, after) == shown


def test_claude_runs_without_tools_in_an_empty_folder(fake_cli: Fake) -> None:
    log = fake_cli("claude", "print('<insert> more</insert>')")
    got = Suggester().suggest("claude", "", "We show", "")
    assert got == {"status": "ok", "suggestion": " more"}
    argv, cwd, files = _calls(log)[0]
    assert argv[argv.index("--model") + 1] == "haiku" and argv[argv.index("--tools") + 1] == ""
    assert files == [] and Path(cwd).name.startswith("leafgit-suggest-")
    assert not Path(cwd).exists()


def test_codex_may_run_outside_a_repository(fake_cli: Fake) -> None:
    log = fake_cli("codex", "print('<insert>x</insert>')")
    assert Suggester().suggest("codex", "m1", "a", "")["suggestion"] == "x"
    argv = _calls(log)[0][0]
    assert "--skip-git-repo-check" in argv and argv[argv.index("--model") + 1] == "m1"


def test_without_a_model_it_says_why(fake_cli: Fake) -> None:
    got = Suggester().suggest("agy", "", "a", "")
    assert got["status"] == "unavailable" and "PATH" in got["message"]


def test_requests_are_rate_limited(fake_cli: Fake) -> None:
    fake_cli("claude", "print('<insert>x</insert>')")
    clock = Clock()
    suggester = Suggester(clock)
    ask = lambda: suggester.suggest("claude", "", "a", "")["status"]  # noqa: E731
    assert ask() == "ok"
    assert ask() == "rate_limited"  # too soon
    for _ in range(ai_suggest.PER_MINUTE - 1):
        clock.now += ai_suggest.MIN_GAP
        assert ask() == "ok"
    clock.now += ai_suggest.MIN_GAP
    assert ask() == "rate_limited"  # the minute is full
    clock.now += 60
    assert ask() == "ok"


def _wait_for(check: Callable[[], bool]) -> None:
    end = time.monotonic() + 20
    while not check():
        assert time.monotonic() < end
        time.sleep(0.02)


@pytest.mark.parametrize("newer", ["cancel", "request"])
def test_a_stale_request_is_stopped(fake_cli: Fake, newer: str) -> None:
    log = fake_cli(
        "claude",
        "if 'slow' in sys.argv[-1].split('<before>')[-1]:\n    time.sleep(60)\n"
        "print('<insert>x</insert>')",
    )
    clock = Clock()
    suggester = Suggester(clock)
    got: list[dict[str, str]] = []
    first = threading.Thread(target=lambda: got.append(suggester.suggest("claude", "", "slow", "")))
    first.start()
    _wait_for(lambda: log.exists() and suggester._proc is not None)
    if newer == "cancel":
        suggester.cancel()
    else:
        clock.now += ai_suggest.MIN_GAP
        assert suggester.suggest("claude", "", "fast", "")["status"] == "ok"
    first.join(timeout=20)
    assert got == [{"status": "superseded", "suggestion": ""}]


def test_overtaken_before_the_cli_started(monkeypatch: pytest.MonkeyPatch) -> None:
    suggester = Suggester()
    stopped: list[Any] = []
    monkeypatch.setattr(ai_suggest, "_kill", stopped.append)

    def run(*_args: Any, on_start: Callable[[Any], None], **_kwargs: Any) -> str:
        suggester.cancel()
        on_start("late process")
        return "<insert>x</insert>"

    monkeypatch.setattr(ai_suggest, "run_agent", run)
    assert suggester.suggest("claude", "", "a", "")["status"] == "superseded"
    assert "late process" in stopped and suggester._proc is None


def test_routes(config_dir: Path, fake_cli: Fake) -> None:
    fake_cli("claude", "print('<insert> more</insert>')")
    client = TestClient(create_app(config_dir))
    body = {"provider": "claude", "before": "We show"}
    assert client.post("/api/ai/suggest", json=body).json()["suggestion"] == " more"
    for field, size in (("before", ai_suggest.MAX_BEFORE), ("after", ai_suggest.MAX_AFTER)):
        too_much = {**body, field: "x" * (size + 1)}
        assert client.post("/api/ai/suggest", json=too_much).status_code == 422
    assert client.post("/api/ai/suggest/cancel").json() == {"cancelled": True}


def test_completions_know_the_papers_commands_and_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def write(name: str, text: str = "") -> None:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")

    write(
        "main.tex",
        "\\newcommand{\\vect}[1]{#1}\n\\renewcommand\\two[2][d]{#2}\n% \\newcommand{\\hidden}{}\n"
        "\\def\\pair#1#2{}\n\\DeclareMathOperator*{\\argmax}{arg\\,max}\n",
    )
    write("macros.sty", "\\providecommand{\\R}{R}\n\\newtheorem{claim}{Claim}\n")
    write("sections/a.tex", "\\newenvironment{boxed}{}{}\n")
    write("images/plot.png")
    write("images/drawn.tex")
    write("images/drawn.pdf")  # built from drawn.tex, still a figure of its own
    write("main.pdf")
    write("refs.bib")
    for skipped in ("others/data.png", "build/main.png", ".git/x.png", ".hidden.png"):
        write(skipped)
    got = latex_tools.completions(tmp_path, "main.tex")
    assert {c["name"]: c["args"] for c in got["commands"]} == {
        "R": 0,
        "argmax": 0,
        "pair": 2,
        "two": 1,
        "vect": 1,
    }
    assert got["environments"] == ["boxed", "claim"]
    assert got["files"] == {
        "tex": ["images/drawn.tex", "sections/a.tex"],
        "image": ["images/plot.png"],
        "bib": ["refs.bib"],
    }
    # paths are read from the folder of the main file
    write("paper/main.tex")
    assert (
        "../images/plot.png"
        in latex_tools.completions(tmp_path, "paper/main.tex")["files"]["image"]
    )
    monkeypatch.setattr(latex_tools, "MAX_LISTED", 1)
    assert len(latex_tools._project_files(tmp_path)) == 1


def test_the_papers_language_is_asked_for() -> None:
    from leafgit.ai_suggest import prompt_for

    assert "written in Vietnamese" in prompt_for("a", "", "vi")
