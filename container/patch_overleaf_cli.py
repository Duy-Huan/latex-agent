#!/usr/bin/env python3
"""Patch overleaf-cli 3deb40f for LeafGit (run at image build).

1. Overleaf sends each line of a document as UTF-8 bytes read as Latin-1. The CLI uses them
   as they are, so `read` returns garbage and `edit` computes its change against the wrong
   text: the server never acknowledges it and any paper with accents stops syncing.
2. `files` lists paths without ids, so nothing can be placed in a folder or deleted. Add
   `tree` (paths with ids, folders included) and `delete-file` (uploaded, non-document files).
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

PATCHES = (
    ("lib/socket.mjs", DECODE_ANCHOR, DECODE_FIXED),
    ("bin/overleaf.mjs", COMMAND_ANCHOR, COMMANDS + COMMAND_ANCHOR),
)

root = Path(sys.argv[1])
for relative, anchor, replacement in PATCHES:
    target = root / relative
    source = target.read_text(encoding="utf-8")
    if source.count(anchor) != 1:
        sys.exit(f"overleaf-cli changed: cannot patch {target}")
    target.write_text(source.replace(anchor, replacement), encoding="utf-8")
