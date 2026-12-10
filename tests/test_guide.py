from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit import guide
from leafgit.cli import app
from leafgit.web.app import create_app

TEXT = """# Guide
Why it exists.

## Install it
```bash
## not a heading
```

## Sync with Overleaf
Both ways.
"""


def test_sections_and_search(tmp_path: Path) -> None:
    path = tmp_path / "g.md"
    path.write_text(TEXT, encoding="utf-8")
    assert [s["id"] for s in guide.sections(path)] == [
        "introduction",
        "install-it",
        "sync-with-overleaf",
    ]
    assert guide.find("overleaf sync", path)[0]["title"] == "Sync with Overleaf"
    assert guide.find("Install it", path)[0]["id"] == "install-it"
    assert guide.find("nothing", path) == [] and guide.find("", path) == []
    assert guide.sections(tmp_path / "missing.md") == []


def test_cli_and_api(config_dir: Path, tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "g.md"
    path.write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(guide, "_PACKAGED", path)
    run = CliRunner().invoke
    listing = run(app, ["guide"])
    assert listing.exit_code == 0 and "sync-with-overleaf" in listing.output
    assert "Both ways." in run(app, ["guide", "overleaf"]).output
    assert run(app, ["guide", "nothing"]).exit_code == 1
    client = TestClient(create_app(config_dir=config_dir))
    assert client.get("/api/guide").json()["sections"][1]["id"] == "install-it"
    monkeypatch.setattr(guide, "_PACKAGED", tmp_path / "missing")
    monkeypatch.setattr(guide, "_SOURCE", tmp_path / "missing")
    assert run(app, ["guide"]).exit_code == 1
