"""The JavaScript that packaging/patch_overleaf_cli.py puts into overleaf-cli."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PATCH = Path(__file__).parent.parent / "packaging" / "patch_overleaf_cli.py"

# What each patched file must contain for the patch to apply.
UPSTREAM = {
    "lib/socket.mjs": """export function join(lines, version, ranges, otType) {
    return { lines, version, ranges, otType };
}
export function buildReplaceOps(oldContent, newContent) {
  const ops = [];
  if (oldContent.length > 0) ops.push({ d: oldContent, p: 0 });
  if (newContent.length > 0) ops.push({ i: newContent, p: 0 });
  return ops;
}
""",
    "bin/overleaf.mjs": """    else if (a === '--apply') flags.apply = true;
      cookie = flags.cookie;
          if (currentContent === newContent) { out({ success: true, message: 'No changes needed' }); break; }
    case 'files': {
""",  # noqa: E501
}

# Applies the ops the way Overleaf does, one after another.
CHECK = r"""
import { buildReplaceOps } from './lib/socket.mjs';
const apply = (text, ops) => ops.reduce((s, op) => {
  if (op.i !== undefined) return s.slice(0, op.p) + op.i + s.slice(op.p);
  if (s.slice(op.p, op.p + op.d.length) !== op.d) throw new Error('wrong delete');
  return s.slice(0, op.p) + s.slice(op.p + op.d.length);
}, text);
const atoms = ['a', 'b', ' ', '\n', '\\cite', '{', '}', 'é', 'ệ', '😀', '.', '\r', 'word'];
let seed = 7;
const next = (n) => (seed = (seed * 48271) % 2147483647) % n;
const text = () => Array.from({ length: next(60) }, () => atoms[next(atoms.length)]).join('');
for (let round = 0; round < 3000; round++) {
  const [before, after] = [text(), text()];
  if (apply(before, buildReplaceOps(before, after)) !== after) throw new Error('not rebuilt');
}
const long = Array.from({ length: 5000 }, (_, i) => `line ${i} of the paper\n`).join('');
const edited = long.replace('line 5 of', 'line 5 in').replace('4000 of the', '4000 of this');
const ops = buildReplaceOps(long, edited);
const touched = ops.map((op) => op.d ?? op.i).sort().join(',');
if (touched !== 'in,of,the,this') throw new Error(`sent more than the changed words: ${touched}`);
if (apply(long, buildReplaceOps(long, long.replaceAll('paper', 'thesis'))) === long) {
  throw new Error('a rewrite was lost');
}
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_patched_edit_sends_only_the_changed_words(tmp_path: Path) -> None:
    for relative, source in UPSTREAM.items():
        (tmp_path / relative).parent.mkdir(exist_ok=True)
        (tmp_path / relative).write_text(source, encoding="utf-8")
    subprocess.run([sys.executable, str(PATCH), str(tmp_path)], check=True)

    cli = (tmp_path / "bin" / "overleaf.mjs").read_text(encoding="utf-8")
    assert "'--expect-file'" in cli and "CHANGED_ON_OVERLEAF" in cli

    (tmp_path / "check.mjs").write_text(CHECK, encoding="utf-8")
    subprocess.run(["node", "check.mjs"], cwd=tmp_path, check=True)
