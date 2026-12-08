"""What rpm and dnf report about TeX Live."""

import subprocess

import pytest
from typer.testing import CliRunner

from leafgit import updates
from leafgit.cli import app


@pytest.mark.parametrize(
    ("code", "out", "expected"),
    [
        (0, "", 0),
        (100, "texlive-a.noarch 1 updates\ntexlive-b.noarch 2 updates\nObsoleting\n", 2),
        (1, "", None),
    ],
)
def test_tex_pending(
    monkeypatch: pytest.MonkeyPatch, code: int, out: str, expected: int | None
) -> None:
    asked: list[list[str]] = []

    def run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        asked.append(cmd)
        return subprocess.CompletedProcess(cmd, code, out)

    monkeypatch.setattr(updates.subprocess, "run", run)
    assert updates.tex_pending(refresh=True) == expected
    assert asked == [["dnf", "-q", "check-upgrade", "--refresh", "texlive*"]]


def test_tex_year_and_missing_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    done = subprocess.CompletedProcess([], 0, "20260301")
    monkeypatch.setattr(updates.subprocess, "run", lambda cmd, **_: done)
    assert updates.tex_year() == "2026"

    def absent(cmd: list[str], **_: object) -> None:
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(updates.subprocess, "run", absent)
    assert updates.tex_year() == "" and updates.tex_pending() is None


@pytest.mark.parametrize("year", ["2026", ""])
def test_info_shows_tex_live_when_installed(monkeypatch: pytest.MonkeyPatch, year: str) -> None:
    monkeypatch.setattr(updates, "tex_year", lambda: year)
    output = CliRunner().invoke(app, ["info"]).output
    assert ("TeX Live     2026" in output) == bool(year)
