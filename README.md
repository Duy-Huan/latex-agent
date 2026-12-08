# LeafGit (`lgit`)

**Local-first LaTeX authoring, GitHub version control, and Overleaf Free sync platform** — packaged as a Fedora RPM wrapping a rootless **Podman Quadlet** container with:

1. **CLI (`leafgit` / `lgit`)**: Manage the container (`leafgit`), register local Git paper repos (`lgit register`), compile locally with TeX Live, lint/initialize repo layouts (`lgit repo init` / `check`), and run safe 3-way Git <-> Overleaf Free sync (powered by [`dylantmoore/overleaf-cli`](https://github.com/dylantmoore/overleaf-cli)).
2. **MCP Server (`FastMCP`, 55 tools)**: Serves Streamable HTTP (`/mcp`, `/mcp/http`), SSE (`/mcp/sse`), and `stdio` so AI agents (Claude Code, Antigravity, Codex) can read/write `.tex`/`.bib`, compile locally, check repo layout, commit/push to GitHub, and sync with Overleaf.
3. **Web IDE & Sync Dashboard (`FastAPI` + `WebSocket`, 7 Tabs)**: LaTeX IDE + live PDF preview, 3-Way Git & Overleaf Sync Monitor, MCP Playground, Visual Reference Manager (Google/Semantic Scholar), AI Sessions & Live Model Pool, PaperOrchestra / Skills / Reviewer Revision Matrix, and NotebookLM 3-Pane Studio.

> **Documentation:**
> - System architecture (Vietnamese): [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
> - Full User Guide (Vietnamese, with screenshots & CLI reference): [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)
> - Standard Paper & Thesis Repository Layout (Vietnamese): [`docs/PROJECT_LAYOUT.md`](docs/PROJECT_LAYOUT.md)
> - Instructions for AI agents writing papers: [`AGENT.md`](AGENT.md)

---

## 1. Install (Fedora RPM — Recommended)

Download the `.noarch.rpm` from the latest [GitHub Release](https://github.com/Duy-Huan/leafgit/releases) and install it on your Fedora host (requires `podman` and `python3`):

```bash
sudo dnf install ./leafgit-*.noarch.rpm
```

If you run AI CLIs inside a Fedora **Toolbx** container (e.g. `ai-agents`), create two symlinks inside that Toolbx once so `leafgit` and `lgit` forward to the host via `flatpak-spawn --host`:

```bash
sudo ln -s /run/host/usr/bin/leafgit /usr/local/bin/leafgit
sudo ln -s /run/host/usr/bin/lgit /usr/local/bin/lgit
```

> **Maintainer note:** On first release, set the GitHub Container Registry package (`ghcr.io/duy-huan/leafgit`) visibility to **Public** once in GitHub package settings so users can pull the image without authenticating to GHCR.

---

## 2. Start & Manage LeafGit

```bash
leafgit up           # Generate mounts, start container & host bridge
leafgit status       # Container state, Web UI/MCP health, registered repos
leafgit logs -f      # Follow container logs
leafgit update       # Install the newest release (asks for your password)
leafgit down         # Stop container and bridge units
leafgit mcp-config   # Print MCP config snippets for Claude Code & Antigravity
```

- **Web UI:** `http://127.0.0.1:8080`
- **MCP (Streamable HTTP):** `http://127.0.0.1:8090/mcp`
- `leafgit status` shows **container** status; `lgit status` (or `leafgit -- status`) shows the active **paper's** Git and Overleaf status.

### Register & Inspect Paper Repositories

Only explicitly registered Git repositories are mounted into the container. Run `lgit register` inside each paper repo (or use **Open Project…** in the Web UI):

```bash
cd ~/papers/my-paper
lgit register --name my-paper --overleaf-id <OVERLEAF_PROJECT_ID>
lgit ps               # List registered projects (state, branch, changes, Overleaf link, path; * = active)
lgit ps --json        # Machine-readable project list for scripts and AI agents
# Pick the paper's existing Overleaf project / NotebookLM notebook; the choice is locked
lgit link overleaf -p my-paper
lgit link notebooklm -p my-paper
# Later, to stop mounting a repo (files on disk are untouched):
lgit unregister
```

Registering or unregistering updates `~/.config/containers/systemd/leafgit.container.d/mounts.conf` and **restarts the container** (waiting for any active sync lock to finish). Registered repos must be Git repositories (or Git worktrees) under `$HOME` or `/mnt`, with no spaces/special characters, no hidden parent directories, and on a SELinux-labelled filesystem (`btrfs`, `ext2`, `ext3`, `ext4`, or `xfs`) when SELinux is enforcing.

---

### Settings and updates

**⚙ Settings** gathers accounts, paper links, projects, auto-sync, agent connection, theme and updates. On the RPM install LeafGit checks GitHub daily for a new release and shows a dot; **Update** downloads it, asks for your password on the host and restarts. Installing 1.7.0 itself is done by hand once.

## 3. Sign In (GitHub, Overleaf, NotebookLM)

Open **🔐 Accounts** (part of **⚙ Settings**) in the top bar of the Web UI (`http://127.0.0.1:8080`):

- **GitHub:** Uses **`gh auth login` only** (no Personal Access Tokens anywhere). Click **Sign in with Firefox** in the Accounts modal to start the device flow (opens Firefox to `https://github.com/login/device` and shows the one-time code), or run:
  ```bash
  lgit auth github          # Sign in via gh device flow
  lgit auth github --logout # Sign out
  ```
- **Overleaf & NotebookLM:** Click **Sign in with Firefox** in the Accounts modal. LeafGit opens Firefox with an isolated profile (`~/.local/share/leafgit/firefox`), verifies the session, and imports cookies without touching your personal browser profile.
  - For Overleaf, pasting an `overleaf_session2` cookie manually in the Web UI or via `lgit auth overleaf --cookie "overleaf_session2=..."` still works.

---

## 4. Repository Layout & Sync Rules

Initialize or verify a paper or thesis repository layout at any time:

```bash
lgit repo init --title "My Paper"              # or --type thesis (never overwrites existing files)
lgit repo check                                # check layout rules; --strict fails on warnings too
lgit repo init-lfs                             # configure Git LFS for .paper_materials/ and others/
```

**What goes to GitHub vs Overleaf:**

- **Git-ignored files** never go to Overleaf — **except** PDF figures included by `\includegraphics` (e.g. `images/fig1.pdf`).
- **`others/`**, **`.paper_materials/`**, **`skills/`**, **`.claude/`**, **`AGENT.md`**, **`AGENTS.md`**, and **`CLAUDE.md`** never go to Overleaf.
- All of the above (except Git-ignored files) **do** go to GitHub.

See [`docs/PROJECT_LAYOUT.md`](docs/PROJECT_LAYOUT.md) for the full paper/thesis tree and every `lgit repo check` rule.

---

## 5. MCP Integration (Claude Code / Antigravity)

Run `leafgit mcp-config` to print the exact configuration for your client:

- **Claude Code:**
  ```bash
  claude mcp add --transport http leafgit "http://127.0.0.1:8090/mcp?agent=claude"
  ```
- **Antigravity (`agy`):** add to `mcp_config.json`:
  ```json
  {
    "mcpServers": {
      "leafgit": {
        "type": "http",
        "url": "http://127.0.0.1:8090/mcp?agent=agy"
      }
    }
  }
  ```

---

## Global Paper Skills

`global-skills/` holds six skills that raise the quality of agent-written papers: workflow order, prose, facts and citations, figures and tables, adversarial review, and release safety. Install them for Claude Code, agy, Orca and Hermes Agent, then verify:

```bash
global-skills/install-global-skills.sh          # copies to ~/.agents/global-skills and links each agent
global-skills/verify_global_skills.py           # frontmatter, copies, links (needs PyYAML)
global-skills/verify_global_skills.py --live    # also asks the claude and agy CLIs (uses a little quota)
```

## 6. Uninstall

`leafgit uninstall` stops LeafGit and removes its mounts, units, images and paper skills; settings and sign-ins stay unless you add `--purge`.

```bash
leafgit uninstall          # add --purge to drop settings and sign-ins too
sudo dnf remove leafgit
```

Paper repositories are never touched. Inside a Toolbx also remove `/usr/local/bin/leafgit` and `/usr/local/bin/lgit`.

---

## 7. Local Development & Testing

For development, `docker-compose.yml` builds `Containerfile` locally and mounts `./papers` (Web UI & MCP on `http://localhost:8765`):

```bash
mkdir -p ~/.config/leafgit ~/.config/overleaf-cli ./papers
podman-compose up -d --build
```

Run checks and tests locally (100% coverage across `leafgit/` and `packaging/`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
ruff format --check .
mypy leafgit packaging/*.py
pytest
```
