#!/usr/bin/python3
"""`lgit` as installed by the RPM, from /usr/lib/leafgit."""

import os
import sys

root = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, root)

from leafgit.cli import main  # noqa: E402

sys.argv[0] = "lgit"
sys.exit(main())
