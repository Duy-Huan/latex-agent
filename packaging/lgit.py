#!/usr/bin/python3
"""`lgit` as installed by the RPM, from /usr/lib/leafgit."""

import os
import sys
import warnings

root = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [root, os.path.join(root, "vendor")]

# Fedora's mcp and pydantic-settings warn about this on every command.
warnings.filterwarnings("ignore", message=".*has an incomplete definition")

from leafgit.cli import main  # noqa: E402

sys.argv[0] = "lgit"
sys.exit(main())
