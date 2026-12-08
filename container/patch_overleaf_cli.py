#!/usr/bin/env python3
"""Fix overleaf-cli reading every non-ASCII document as mojibake (run at image build).

Overleaf sends each line of a document as UTF-8 bytes read as Latin-1. overleaf-cli 3deb40f
uses them as they are, so `read` returns garbage and `edit` computes its change against the
wrong text: the server never acknowledges it and any paper with accents stops syncing.
"""

import sys
from pathlib import Path

ANCHOR = "return { lines, version, ranges, otType };"
FIXED = r"""// Patched by LeafGit: each line arrives as UTF-8 bytes read as Latin-1
    const decode = (l) =>
      /^[\x00-\xff]*$/.test(l) ? Buffer.from(l, 'latin1').toString('utf8') : l;
    return { lines: lines.map(decode), version, ranges, otType };"""

target = Path(sys.argv[1]) / "lib" / "socket.mjs"
source = target.read_text(encoding="utf-8")
if source.count(ANCHOR) != 1:
    sys.exit(f"overleaf-cli changed: cannot patch {target}")
target.write_text(source.replace(ANCHOR, FIXED), encoding="utf-8")
