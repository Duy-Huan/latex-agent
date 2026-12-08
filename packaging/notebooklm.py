#!/usr/bin/python3
"""The `notebooklm` command of the copy shipped in the RPM."""

import os
import sys

sys.path[:0] = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "vendor")
]

from notebooklm.notebooklm_cli import main  # noqa: E402

sys.exit(main())
