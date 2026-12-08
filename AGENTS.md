# AGENTS.md

Rules for agents developing this repository. See `CLAUDE.md` for full architecture and testing details.

## Git workflow

- **Worktree branches stay local.** Commit in the worktree and never push that branch to GitHub.
- **`dev` is the integration branch.** Work from every worktree is merged into `dev`, and `dev` is pushed.
- **`main` only takes `dev`**, through a `dev` -> `main` pull request, once all CI checks pass. Never commit or push to `main` directly.
- Merging into `main` publishes a release (container image to GHCR + noarch RPM on GitHub Releases), so merge only when the user asks.

## Key codebase rules

- **Host wrapper (`packaging/leafgit_host.py`)**: stdlib only (no `leafgit` or third-party imports), tested in `tests/test_host_wrapper.py`. Pytest coverage includes both `leafgit/` and `packaging/` at 100%.
- **Host trust boundary**: the container can write to `~/.config/leafgit`, so **nothing read from `~/.config/leafgit` is trusted by the host**. Re-validate every path and request (`allowed`, `labelled`, `git_folder`, symlink checks, `O_NOFOLLOW`, atomic `os.replace`) before writing mounts or running host actions.
- **Host bridge (`leafgit/host_bridge.py`)**: file-based container -> host IPC under `<config>/bridge/` for `gh auth login` (the only GitHub sign-in path; no PATs), Firefox profile sign-in for Overleaf/NotebookLM, and host project registration.
- **Repo layout & Overleaf sync (`leafgit/repo_layout.py`, `leafgit/overleaf_wrapper.py`, `leafgit/sync_engine.py`)**: `init_layout` never moves, renames, or overwrites existing files. `DATA_DIR` (`others/`), `AGENT_NOTES` (`AGENT.md`, `AGENTS.md`, `CLAUDE.md`), `IGNORED_DIRS`, and untracked Git-ignored (`withheld_files()`) files never go to Overleaf (except PDF figures included via `\includegraphics`); all non-ignored files go to GitHub.

## Verification commands

```bash
ruff check .
ruff format --check .
mypy leafgit packaging/leafgit_host.py
pytest
# RPM package build:
LEAFGIT_VERSION=<version> nfpm package --config nfpm.yaml --packager rpm --target dist
```
