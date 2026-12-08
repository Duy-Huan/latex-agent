#!/usr/bin/python3
"""The `overleaf` command: runs the overleaf plugin in use (shipped or updated)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

from leafgit.plugins import plugin  # noqa: E402

program = plugin("overleaf").folder / "overleaf-cli" / "bin" / "overleaf.mjs"
os.execvp("node", ["node", str(program), *sys.argv[1:]])
