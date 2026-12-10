from pathlib import Path

from leafgit import __version__


def test_this_version_has_release_notes() -> None:
    """The GitHub release publishes this file; a version without it does not ship."""
    notes = Path(__file__).resolve().parent.parent / "docs" / "releases" / f"v{__version__}.md"
    assert notes.is_file() and "\n- " in notes.read_text(encoding="utf-8")
