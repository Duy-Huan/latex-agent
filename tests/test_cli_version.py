"""`lgit --version` says which version is in use."""

import pytest
from typer.testing import CliRunner

from leafgit import __version__
from leafgit.cli import app


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version(flag: str) -> None:
    result = CliRunner().invoke(app, [flag])
    assert result.exit_code == 0
    assert result.output.strip() == f"LeafGit {__version__}"
