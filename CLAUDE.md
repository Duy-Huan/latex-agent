# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

LeafGit (`lgit`) is a local-first LaTeX authoring tool that links local Git paper repos to GitHub and Overleaf Free. It ships a Typer CLI, a FastMCP server and a FastAPI Web IDE. `docs/USER_GUIDE.md` (linked from the README, written for users in Vietnamese) has the full CLI manual.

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
mypy leafgit
pytest                           # fails below 100% coverage

pytest tests/test_sync_engine.py --no-cov
pytest tests/test_sync_engine.py::<test_name> --no-cov

# E2E: a standalone script, not collected by pytest. Needs pdflatex and `playwright install chromium`.
python tests/e2e_playwright.py --screenshots-dir <dir>

lgit ui --host 0.0.0.0 --port 8765   # Web IDE
lgit mcp                             # MCP over stdio

podman build -t localhost/leafgit:latest -f Containerfile .
podman-compose up -d
```

Use `--no-cov` when running a subset, otherwise the coverage gate in `addopts` fails the run.

CI (Python 3.12, minimum 3.11) runs lint, mypy, pytest and E2E. A push to `main` then tags and releases `v<version>` from `pyproject.toml` if that tag does not exist, so a version bump on `main` publishes a release. The version is repeated in `pyproject.toml`, `leafgit/__init__.py` and the `FastAPI(...)` call in `leafgit/web/app.py`.

## Architecture

### Three front ends over shared modules

`cli.py`, `mcp_server.py` and `web/app.py` are separate entry points over the same domain modules in `leafgit/`. Logic belongs in a domain module; a feature is often exposed in all three. Many domain imports are deliberately local to the function that uses them.

- **MCP**: a tool needs both the `@mcp.tool()` decorator and an entry in `MCP_TOOL_FUNCTIONS`. The dict drives the Web UI manifest and `/api/mcp/call`, which goes through `invoke_mcp_tool` for audit logging. The same `mcp` object serves stdio and SSE (`/mcp/sse?agent=...`, mounted inside the web app).
- **Web**: all routes are closures inside `create_app(config_dir, auth_token)`. `LEAFGIT_AUTH_TOKEN` protects `/api/*` and `/mcp/*` through HTTP middleware. That middleware does not cover WebSockets: `/ws/pty` and `/ws/events` check the token and the `Origin` header themselves. The middleware also rejects cross-origin state-changing requests and, without a token, unknown public host names (`LEAFGIT_ALLOWED_HOSTS`).
- **Frontend**: one file, `web/static/index.html`, with no build step. Tailwind, CodeMirror, PDF.js and xterm load from CDNs.

### State lives in two places

- **Per machine**, in `LEAFGIT_CONFIG_DIR` (default `~/.config/leafgit`): `projects.yaml` (`registry.py`: projects, active project, node role), `agent_sessions.db` (SQLite WAL) and `events.jsonl` (`event_bus.py`).
- **Per paper repo**: `.leafgit/sync_state.json` (SHA-256 snapshot), `.paper_materials/` (materials, orchestra state, reviews, agent session log) and `skills/`.

MCP tools construct `ProjectRegistry()` with no arguments, so they find config through the environment. This is why `/api/mcp/call` temporarily sets `LEAFGIT_CONFIG_DIR`.

`EventBus` fans out to subscribers in the same process only. Events from the CLI or stdio MCP are appended to `events.jsonl` but are not pushed to `/ws/events` clients.

### Overleaf sync

`overleaf_wrapper.py` shells out to the external `overleaf` binary (npm package `dylantmoore/overleaf-cli`). The image pins it and patches it (`container/patch_overleaf_cli.py`): non-ASCII reading, plus the `tree` and `delete-file` commands. An unpatched install cannot edit documents containing accents, create files in new folders or delete remote files. It also owns `IGNORED_DIRS`, `IGNORED_SUFFIXES` and `TEXT_SUFFIXES`, which other modules reuse. `is_ignored_path` is the single rule for what is never pushed, extracted or deleted remotely.

`sync_engine.py` does the 3-way sync: auto-backup commit, mirror the Overleaf zip onto the `leafgit/overleaf-remote` branch, merge into the user's branch (abort on conflict), optionally push to GitHub, then push changed files to Overleaf by hash.

These paths are destructive: mirror mode deletes local files absent from the Overleaf zip, and pushing deletes remote files removed locally. Front ends go through `SyncEngine` (`sync_bidirectional`, `mirror_pull`, `mirror_push`), which keeps Git-ignored files and only deletes remotely what an earlier sync had merged here; calling `OverleafClient.pull`/`push` with `mirror=True` directly skips those guards. A write is trusted only after downloading Overleaf again. `mirror_push` reads Overleaf first and leaves what was edited or deleted there unless `force` is set; what it did not do is in `push_report()`, which every front end must show. Untracked Git-ignored files (`withheld_files`) are never sent, and ignored figures changed on Overleaf are not overwritten. A partial push keeps the old merge base only for the paths it held back. `.pdf` is in `IGNORED_SUFFIXES`; only PDFs that the sources include (`referenced_pdfs`) are synced. Documents over `MAX_DOC_CHARS` (Overleaf's 2 MB limit) are skipped and reported.

### Embedded scripts

`remote_bridge.py` and `orca_pool.py` hold standalone, stdlib-only Python scripts as string literals (Claude Code hook, agent bridge, Orca sidecar) that get written out and run elsewhere. They cannot import `leafgit`. Some `def`s that look top-level in a grep of these files are inside those strings and are not importable module functions.

## Testing

External binaries and services (`overleaf`, `notebooklm`, `orca`, HTTP APIs) are faked in tests. `tests/conftest.py` provides `config_dir`, which isolates `LEAFGIT_CONFIG_DIR`, and `sample_git_repo`, a real Git repo. Use `config_dir` in any test that touches registry, session or event state.
