"""Light mode must cover every hand-picked colour of the Web UI."""

from __future__ import annotations

import re
from pathlib import Path

PAGE = (Path(__file__).parents[1] / "leafgit/web/static/index.html").read_text(encoding="utf-8")
DARK_ON_PURPOSE = {"bg-[#09090b]", "bg-[#d97757]"}  # the terminal; a solid button


def test_every_hand_picked_colour_has_a_light_value() -> None:
    classes = set(
        re.findall(r"(?<![\w-])((?:[a-z-]+:)?(?:bg|text|from|via|to)-\[#\w{6}\](?:/\d+)?)", PAGE)
    )
    missing = [
        name
        for name in sorted(classes - DARK_ON_PURPOSE)
        if "html.light ." + re.sub(r"([^\w-])", r"\\\1", name) not in PAGE
    ]
    assert not missing, f"add `html.light` rules for: {missing}"


def test_neutral_colours_and_the_editor_follow_the_theme() -> None:
    assert "colors: { zinc: flip('zinc'), slate: flip('slate') }" in PAGE
    assert "window.applyEditorTheme" in PAGE
