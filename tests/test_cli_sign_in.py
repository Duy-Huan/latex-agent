"""`lgit auth overleaf` and `lgit auth notebooklm` open Firefox and report the outcome."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from leafgit.cli import app
from leafgit.desktop import Desktop


@pytest.mark.parametrize("provider", ["overleaf", "notebooklm"])
@pytest.mark.parametrize(("state", "code"), [("success", 0), ("error", 1)])
def test_browser_sign_in(
    config_dir: Path, monkeypatch: pytest.MonkeyPatch, provider: str, state: str, code: int
) -> None:
    opened: list[str] = []

    def fake(self: Desktop, name: str, server: str = "") -> None:
        opened.append(name)
        self.set_status(f"login-{name}", state, "Firefox was closed.")

    monkeypatch.setattr(Desktop, "browser_login", fake)
    result = CliRunner().invoke(app, ["auth", provider])
    assert result.exit_code == code, result.output
    assert opened == [provider]
    assert ("Signed in to" if code == 0 else "Firefox was closed.") in result.output
