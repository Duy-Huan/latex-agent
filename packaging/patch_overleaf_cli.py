#!/usr/bin/env python3
"""Patch overleaf-cli 3deb40f for LeafGit (run when the RPM is built).

1. Overleaf sends each line of a document as UTF-8 bytes read as Latin-1. The CLI uses them
   as they are, so `read` returns garbage and `edit` computes its change against the wrong
   text: the server never acknowledges it and any paper with accents stops syncing.
2. `files` lists paths without ids, so nothing can be placed in a folder or deleted. Add
   `tree` (paths with ids, folders included) and `delete-file` (uploaded, non-document files).
3. A full `edit` deletes the whole document and inserts the new one, which drops comments
   and clobbers what a collaborator is typing. Send only the words that changed.
5. `login --cookie` takes the secret as an argument. With `-` it reads stdin.
4. `edit` overwrites whatever is there. Add `--expect-file`: refuse with CHANGED_ON_OVERLEAF
   unless the document still holds that text (or already holds the new one).
"""

import sys
from pathlib import Path

DECODE_ANCHOR = "return { lines, version, ranges, otType };"
DECODE_FIXED = r"""// Patched by LeafGit: each line arrives as UTF-8 bytes read as Latin-1
    const decode = (l) =>
      /^[\x00-\xff]*$/.test(l) ? Buffer.from(l, 'latin1').toString('utf8') : l;
    return { lines: lines.map(decode), version, ranges, otType };"""

COMMAND_ANCHOR = "    case 'files': {"
COMMANDS = r"""    // Added by LeafGit
    case 'tree': {
      const projectId = positional[0];
      if (!projectId) die('Usage: overleaf tree <project-id>');
      const { sock, projectData } = await connectToProject(session.cookie, projectId);
      sock.close();
      const root = projectData.rootFolder?.[0];
      if (!root) die('Could not read the project tree');
      const entries = [];
      const walk = (folder, prefix) => {
        for (const d of folder.docs || []) {
          entries.push({ path: prefix + d.name, type: 'doc', id: d._id });
        }
        for (const f of folder.fileRefs || []) {
          entries.push({ path: prefix + f.name, type: 'file', id: f._id });
        }
        for (const sub of folder.folders || []) {
          entries.push({ path: prefix + sub.name, type: 'folder', id: sub._id });
          walk(sub, prefix + sub.name + '/');
        }
      };
      walk(root, '');
      out({ rootFolderId: root._id, entries });
      break;
    }

    // Added by LeafGit
    case 'delete-file': {
      const [projectId, fileId] = positional;
      if (!projectId || !fileId) die('Usage: overleaf delete-file <project-id> <file-id>');
      await api.fetchCsrf();
      const res = await api._fetch(`/project/${projectId}/file/${fileId}`, { method: 'DELETE' });
      if (!res.ok) die(`Failed to delete file: ${res.status}`);
      out({ success: true });
      break;
    }

"""

DIFF_ANCHOR = """export function buildReplaceOps(oldContent, newContent) {
  const ops = [];
  if (oldContent.length > 0) ops.push({ d: oldContent, p: 0 });
  if (newContent.length > 0) ops.push({ i: newContent, p: 0 });
  return ops;
}"""
DIFF_FIXED = r"""// Patched by LeafGit: replace only what changed, by line and then by word
function diffTokens(a, b) {
  let head = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head++;
  let tail = 0;
  while (tail < a.length - head && tail < b.length - head
    && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
  const n = a.length - head - tail;
  const m = b.length - head - tail;
  if (n === 0 && m === 0) return [];
  const whole = [[head, head + n, head, head + m]];
  if (n === 0 || m === 0) return whole;
  // Myers' shortest edit script, bounded so that a rewrite stays cheap
  const max = Math.min(n + m, 2000);
  const v = new Int32Array(2 * max + 3);
  const mid = max + 1;
  const trace = [];
  let found = -1;
  for (let d = 0; d <= max && found < 0; d++) {
    trace.push(v.slice(mid - d - 1, mid + d + 2));
    for (let k = -d; k <= d; k += 2) {
      let x = k === -d || (k !== d && v[mid + k - 1] < v[mid + k + 1])
        ? v[mid + k + 1] : v[mid + k - 1] + 1;
      while (x < n && x - k < m && a[head + x] === b[head + x - k]) x++;
      v[mid + k] = x;
      if (x >= n && x - k >= m) { found = d; break; }
    }
  }
  if (found < 0) return whole;
  const matches = [];
  let x = n;
  let y = m;
  for (let d = found; d >= 0; d--) {
    const old = trace[d];
    const at = (k) => old[k + d + 1];
    const k = x - y;
    const down = k === -d || (k !== d && at(k - 1) < at(k + 1));
    const prevK = down ? k + 1 : k - 1;
    const prevX = d === 0 ? 0 : at(prevK);
    const startX = d === 0 ? 0 : (down ? prevX : prevX + 1);
    while (x > startX && y > startX - k) matches.push([--x, --y]);
    x = prevX;
    y = prevX - prevK;
  }
  matches.reverse();
  matches.push([n, m]);
  const hunks = [];
  let i = 0;
  let j = 0;
  for (const [mi, mj] of matches) {
    if (mi > i || mj > j) hunks.push([head + i, head + mi, head + j, head + mj]);
    i = mi + 1;
    j = mj + 1;
  }
  return hunks;
}

export function buildReplaceOps(oldContent, newContent) {
  const lines = (s) => s.match(/[^\n]*\n|[^\n]+$/g) || [];
  // Words, commands, runs of space and single characters; never half of a surrogate pair
  const word = /\s+|\\[A-Za-z]+|[A-Za-z0-9]+|[\uD800-\uDBFF][\uDC00-\uDFFF]|[^\s]/g;
  const words = (s) => s.match(word) || [];
  const offsets = (tokens) => tokens.reduce((o, t) => (o.push(o[o.length - 1] + t.length), o), [0]);
  const oldLines = lines(oldContent);
  const newLines = lines(newContent);
  const lineAt = offsets(oldLines);
  const changes = [];
  for (const [a0, a1, b0, b1] of diffTokens(oldLines, newLines)) {
    const before = words(oldLines.slice(a0, a1).join(''));
    const after = words(newLines.slice(b0, b1).join(''));
    const wordAt = offsets(before);
    for (const [c0, c1, d0, d1] of diffTokens(before, after)) {
      changes.push({
        p: lineAt[a0] + wordAt[c0],
        d: before.slice(c0, c1).join(''),
        i: after.slice(d0, d1).join(''),
      });
    }
  }
  const ops = [];
  // Last change first, so that earlier positions stay valid
  for (const { p, d, i } of changes.reverse()) {
    if (d) ops.push({ d, p });
    if (i) ops.push({ i, p });
  }
  return ops;
}"""

FLAG_ANCHOR = "    else if (a === '--apply') flags.apply = true;\n"
FLAG_FIXED = FLAG_ANCHOR + (
    "    else if (a === '--expect-file' && i + 1 < args.length) flags.expectFile = args[++i];\n"
)

CHECK_ANCHOR = (
    "          if (currentContent === newContent) "
    "{ out({ success: true, message: 'No changes needed' }); break; }\n"
)
CHECK_FIXED = (
    CHECK_ANCHOR
    + r"""          // Added by LeafGit
          if (flags.expectFile != null) {
            const { readFileSync } = await import('node:fs');
            const expected = readFileSync(flags.expectFile, 'utf8');
            const lf = (s) => s.replace(/\r\n/g, '\n');
            if (lf(currentContent) !== lf(expected)) die(`CHANGED_ON_OVERLEAF: ${filePath}`);
          }
"""
)

# `--cookie -` reads it from stdin: an argument shows in every user's process list.
LOGIN_ANCHOR = "      cookie = flags.cookie;\n"
LOGIN_FIXED = (
    "      cookie = flags.cookie === '-' ? readFileSync(0, 'utf8').trim() : flags.cookie;\n"
)

PATCHES = (
    ("bin/overleaf.mjs", LOGIN_ANCHOR, LOGIN_FIXED),
    ("lib/socket.mjs", DECODE_ANCHOR, DECODE_FIXED),
    ("lib/socket.mjs", DIFF_ANCHOR, DIFF_FIXED),
    ("bin/overleaf.mjs", COMMAND_ANCHOR, COMMANDS + COMMAND_ANCHOR),
    ("bin/overleaf.mjs", FLAG_ANCHOR, FLAG_FIXED),
    ("bin/overleaf.mjs", CHECK_ANCHOR, CHECK_FIXED),
)

root = Path(sys.argv[1])
for relative, anchor, replacement in PATCHES:
    target = root / relative
    source = target.read_text(encoding="utf-8")
    if source.count(anchor) != 1:
        sys.exit(f"overleaf-cli changed: cannot patch {target}")
    target.write_text(source.replace(anchor, replacement), encoding="utf-8")
