# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

LeafGit (`lgit`) is a local-first LaTeX authoring tool that links local Git paper repos to GitHub and Overleaf Free. It ships a Typer CLI, a FastMCP server, a FastAPI Web IDE, and a host RPM/Quadlet wrapper (`packaging/leafgit_host.py`). `docs/USER_GUIDE.md` and `docs/PROJECT_LAYOUT.md` (linked from the README, written for users in Vietnamese) document the user workflow, CLI manual, and standard paper/thesis tree.

`docs/ARCHITECTURE.md` (Vietnamese) describes the whole system: components, state, flows, MCP tool groups and safety rules. Keep it current when those change.

`AGENT.md` is **not** about developing this codebase. It tells AI agents how to write papers through a running LeafGit instance.

## Git workflow

- **Worktree branches stay local.** Commit in the worktree and never push that branch to GitHub.
- **`dev` is the integration branch.** Work from every worktree is merged into `dev`, and `dev` is pushed.
- **`main` only takes `dev`**, through a `dev` -> `main` pull request, once all CI checks pass. Never commit or push to `main` directly.
- Merging into `main` publishes a release (see below), so merge only when the user asks.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # add ".[e2e]" for Playwright, ".[notebooklm]" for NotebookLM

ruff check .
ruff format --check .
mypy leafgit packaging/*.py
pytest                           # fails below 100% coverage across leafgit/ and packaging/

pytest tests/test_sync_engine.py --no-cov
pytest tests/test_sync_engine.py::<test_name> --no-cov
pytest tests/test_host_wrapper.py --no-cov

# E2E: a standalone script, not collected by pytest. Needs pdflatex and `playwright install chromium`.
python tests/e2e_playwright.py --screenshots-dir <dir>

lgit ui --host 0.0.0.0 --port 8765   # Web IDE (dev)
lgit mcp                             # MCP over stdio

# Development container
podman build -t localhost/leafgit:latest -f Containerfile .
podman-compose up -d

# Build noarch RPM locally with nfpm (reads LEAFGIT_VERSION). The Quadlet is pinned first:
# sed "s|leafgit:latest$|leafgit:<version>|" packaging/leafgit.container > build/leafgit.container
LEAFGIT_VERSION=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])') \
  nfpm package --config nfpm.yaml --packager rpm --target dist
```

Use `--no-cov` when running a subset, otherwise the coverage gate in `addopts` (`--cov=leafgit --cov=packaging --cov-fail-under=100`) fails the run.

CI (Python 3.12, minimum 3.11) runs lint, `mypy leafgit packaging/*.py`, shellcheck and the global skills check, pytest, E2E, and builds/verifies the noarch RPM with `nfpm` (`nfpm.yaml`). A push to `main` (when `v<version>` does not exist yet) builds and pushes `ghcr.io/duy-huan/leafgit:<version>` and `:latest`, then tags and creates the GitHub Release attaching the `.noarch.rpm`. The version is repeated in `pyproject.toml`, `leafgit/__init__.py` and the `FastAPI(...)` call in `leafgit/web/app.py`.

## Architecture

### Three front ends over shared modules

`cli.py`, `mcp_server.py` and `web/app.py` are separate entry points over the same domain modules in `leafgit/`. Logic belongs in a domain module; a feature is often exposed in all three. Many domain imports are deliberately local to the function that uses them.

- **MCP**: a tool needs both the `@mcp.tool()` decorator and an entry in `MCP_TOOL_FUNCTIONS`. The dict drives the Web UI manifest and `/api/mcp/call`, which goes through `invoke_mcp_tool` for audit logging. The same `mcp` object serves stdio, SSE (`/mcp/sse?agent=...`), and Streamable HTTP (`/mcp` and `/mcp/http?agent=...`), mounted inside the web app.
- **Web**: all routes are closures inside `create_app(config_dir, auth_token)`. `LEAFGIT_AUTH_TOKEN` protects `/api/*`, `/mcp`, and `/mcp/*` through HTTP middleware. That middleware does not cover WebSockets: `/ws/pty` and `/ws/events` check the token and the `Origin` header themselves. The middleware also rejects cross-origin state-changing requests and, without a token, unknown public host names (`LEAFGIT_ALLOWED_HOSTS`).
- **Frontend**: one file, `web/static/index.html`, with no build step. Tailwind, CodeMirror, PDF.js and xterm load from CDNs.

### Links (`leafgit/links.py`, tested in `tests/test_links.py`)

Which Overleaf project and NotebookLM notebook a paper uses is picked by the author from the account's own list and then locked (`ProjectConfig.overleaf_locked`, `NotebookLMConfig.locked`). LeafGit never creates either. Keep it that way: no MCP tool may link, unlock or create, and the CLI commands `link`/`unlock` require a terminal. Changing the Overleaf project drops the sync state and `leafgit/overleaf-remote`.

### Host wrapper, Quadlet packaging, and Host Bridge

- **Host wrapper (`packaging/leafgit_host.py`, tested in `tests/test_host_wrapper.py`)**: packaged by `nfpm.yaml` as `/usr/bin/leafgit` with `/usr/bin/lgit` symlinked to it, alongside Quadlet and systemd user units (`packaging/leafgit.container`, `packaging/leafgit-bridge.path`, `packaging/leafgit-bridge.service`).
  - **Stdlib only**: it runs with system `/usr/bin/python3` on the host and must never import `leafgit` or third-party packages.
  - Inside a Toolbx (`/run/.toolboxenv`), it re-execs itself on the host via `flatpak-spawn --host`.
  - Manages the container (`up`, `down`, `status`, `logs`, `update`, `mcp-config`), registers/unregisters repos by writing `~/.config/containers/systemd/leafgit.container.d/mounts.conf` and restarting `leafgit.service` (holding `sync-*.lock`), and forwards other `lgit` commands into the container.
  - **Security boundary — never trust `~/.config/leafgit`:** because the container has write access to `~/.config/leafgit`, **nothing read from `~/.config/leafgit` is trusted by the host**. The mount list is therefore kept outside it (`~/.local/share/leafgit/mounts.json`), and a path named by a bridge request needs a `zenity` confirmation on the host (`confirm_mount`). Paths are re-validated on every run (`allowed`, `labelled`, `git_folder`, symlink/type checks in `shared_dir`, `O_NOFOLLOW` in `read_json`, atomic temp-file `os.replace` in `write_file`). Bridge requests may only invoke fixed internal commands (`_login`, `_open`) via `systemd-run`.
- **Updates** (`leafgit_host.py` + `packaging/leafgit_update_root.py`, tested in `tests/test_update_root.py`): RPM installs only. A user timer only checks; installing needs a click, then `pkexec` of the root helper, then `_update-finish` run by the new wrapper. **The root helper must never take input from its caller** (arguments, paths, environment): it fetches the latest release of the fixed repository itself and installs only a newer `leafgit` noarch package with a matching digest. Bridge `update` requests carry nothing but their kind.
- **Host bridge (`leafgit/host_bridge.py`, tested in `tests/test_host_bridge.py`)**: container-side file-based IPC under `<config>/bridge/` (`ready`, `requests/*.json`, `status/*.json`) watched by `leafgit-bridge.path`.
  - GitHub sign-in uses **`gh auth login` device flow only** (`lgit auth github [--logout]` or Accounts button; `AuthManager.adopt_gh_login()` runs `gh auth setup-git` and fills missing Git identity; no PAT input in CLI or Web UI).
  - Overleaf and NotebookLM sign-in launch host Firefox with a dedicated profile (`~/.local/share/leafgit/firefox`), extract matching cookies from `cookies.sqlite`, and pipe them via stdin to `lgit auth import-browser <provider>`, which validates in a temporary directory before replacing stored credentials.
  - Project opening (`open_project`) uses host `zenity` folder selection (or an explicit absolute path, confirmed on the host) and calls `register()`.

### Repo layout (`leafgit/repo_layout.py`, tested in `tests/test_repo_layout.py`)

Defines the standard paper (`sections/`) and thesis (`frontmatter/`, `chapters/`) source tree, exposed via `lgit repo init`, `lgit repo check` (`--all`, `--strict`), and MCP tools `init_repo_layout` / `check_repo_layout`. `init_layout` only creates or extends missing skeleton files, `.gitignore` (with negations so logs in `others/` and `.paper_materials/` stay tracked), `.paper_materials/`, `others/data/`, `images/`, and default `skills/`; it never moves, renames, or overwrites existing files. `check_layout` enforces secrets, main `.tex`, broken references (including forbidding imports from `others/`), 2 MB Overleaf doc limit, large files without Git LFS (>50 MB warning, >100 MB error, `lgit repo init-lfs`), ignored data files in `others/` and `.paper_materials/`, loose files/folders, and naming conventions.

### State lives in two places

- **Per machine**, in `LEAFGIT_CONFIG_DIR` (default `~/.config/leafgit`): `projects.yaml` (`registry.py`: projects, active project, node role), `bridge/` (host bridge IPC), `gh/` (`GH_CONFIG_DIR`), `agent_sessions.db` (SQLite WAL) and `events.jsonl` (`event_bus.py`). The host wrapper's mount list is not here: see the security boundary above.
- **Per paper repo**: `.leafgit/sync_state.json` (SHA-256 snapshot), `.paper_materials/` (materials, orchestra state, reviews, agent session log), `others/` (project data/scripts), and `skills/`.

MCP tools construct `ProjectRegistry()` with no arguments, so they find config through the environment. This is why `/api/mcp/call` temporarily sets `LEAFGIT_CONFIG_DIR`.

`EventBus` fans out to subscribers in the same process only. Events from the CLI or stdio MCP are appended to `events.jsonl` but are not pushed to `/ws/events` clients.

### Overleaf sync

`overleaf_wrapper.py` shells out to the external `overleaf` binary (npm package `dylantmoore/overleaf-cli`). The image pins it and patches it (`container/patch_overleaf_cli.py`): non-ASCII reading, the `tree` and `delete-file` commands, `edit` sending only the changed words, and `edit --expect-file`. An unpatched install cannot edit documents containing accents, create files in new folders or delete remote files. It also owns `IGNORED_DIRS`, `IGNORED_SUFFIXES`, `TEXT_SUFFIXES`, `DATA_DIR = "others"`, `AGENT_NOTES = {"AGENT.md", "AGENTS.md", "CLAUDE.md"}`, `is_ignored_path`, `is_local_only`, `referenced_pdfs`, and `withheld_files`, which other modules reuse:

- `_is_private` excludes `DATA_DIR` (`others/`), `AGENT_NOTES` at repo root, and `IGNORED_DIRS` (`.git`, `.claude`, `.leafgit`, `.paper_materials`, `skills`, `__pycache__`, `.venv`, `node_modules`) from Overleaf push, extraction, and remote deletion.
- `withheld_files()` (via `git ls-files --others --ignored`) lists untracked Git-ignored files, which never go to Overleaf, except PDF figures included by `\includegraphics` (`referenced_pdfs`). It raises rather than return nothing when Git cannot read a repository. `compute_file_hashes` still includes them; `SyncEngine._local_hashes` drops them.
- `is_local_only` protects dotfiles, `others/`, `README.md`, `LICENSE`, and `AGENT_NOTES` from local deletion during mirror pulls.

`sync_engine.py` does the 3-way sync: auto-backup commit, mirror the Overleaf zip onto the `leafgit/overleaf-remote` branch, merge into the user's branch (abort on conflict), optionally push to GitHub, then push changed files to Overleaf by hash.

These paths are destructive: mirror mode deletes local files absent from the Overleaf zip, and pushing deletes remote files removed locally. Front ends go through `SyncEngine` (`sync_bidirectional`, `mirror_pull`, `mirror_push`), which keeps Git-ignored files and only deletes remotely what an earlier sync had merged here; calling `OverleafClient.pull`/`push` with `mirror=True` directly skips those guards. A write is trusted only after downloading Overleaf again. Documents are written only if they still match the last download (`expected` in `OverleafClient.push`, `CHANGED_ON_OVERLEAF`); uploads and deletions download once more right before. Files that moved are in `stale`, and `sync_bidirectional` merges and retries up to `STALE_RETRIES` times. `mirror_push` reads Overleaf first and leaves what was edited or deleted there unless `force` is set; what it did not do is in `push_report()`, which every front end must show. Untracked Git-ignored files (`withheld_files`) are never sent, and ignored figures changed on Overleaf are not overwritten. A partial push keeps the old merge base only for the paths it held back. `.pdf` is in `IGNORED_SUFFIXES`; only PDFs that the sources include (`referenced_pdfs`) are synced. Documents over `MAX_DOC_CHARS` (Overleaf's 2 MB limit) are skipped and reported.

### Embedded scripts

`remote_bridge.py` and `orca_pool.py` hold standalone, stdlib-only Python scripts as string literals (Claude Code hook, agent bridge, Orca sidecar) that get written out and run elsewhere. They cannot import `leafgit`. Some `def`s that look top-level in a grep of these files are inside those strings and are not importable module functions.

## Testing

External binaries and services (`overleaf`, `notebooklm`, `orca`, `gh`, `podman`, `systemctl`, `firefox`, `zenity`, HTTP APIs) are faked in tests. `tests/conftest.py` provides `config_dir`, which isolates `LEAFGIT_CONFIG_DIR`, and `sample_git_repo`, a real Git repo. Use `config_dir` in any test that touches registry, session or event state. Coverage is enforced at 100% across both `leafgit/` and `packaging/` (`tests/test_host_wrapper.py`, `tests/test_host_bridge.py`, `tests/test_repo_layout.py`).
