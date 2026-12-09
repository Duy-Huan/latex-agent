# LeafGit for VS Code

Reads and reviews a LaTeX paper through a **running LeafGit server** (`lgit up`). It never talks to Overleaf or GitHub itself: the server does, with the accounts you signed in there.

- **Project files**: browse the tracked files at any branch, tag or commit and open them read-only.
- **Changes**: files that differ from HEAD, with a diff editor; commit all changes (asks first).
- **History** and **Branches**: per-commit file list with diff; switch or create a branch (asks first).
- **Sync now** (Git and Overleaf, dry run first), **Compile**, **Open PDF**.
- **GitHub**: repository, issues and pull requests through the `gh` login on the server; creating one asks first.

Not offered: discarding changes, deleting files or branches, force-push, linking or unlinking Overleaf, managing servers.

Settings: `leafgit.serverUrl` (default `http://127.0.0.1:8765`). If the server requires a token, run **LeafGit: Set server token**; it is kept in VS Code's secret storage.

Install: download the `.vsix` from LeafGit (Git & Sync tab, "VS Code" card), then `code --install-extension leafgit-0.1.0.vsix`.
