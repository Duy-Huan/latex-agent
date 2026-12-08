# LeafGit (`lgit`)

**Local-first LaTeX authoring, GitHub version control, and Overleaf Free sync platform** — an RPM installed inside a Fedora **Toolbx**, next to your agent CLIs, with:

1. **CLI (`lgit`, also `leafgit`)**: Run the server, register local Git paper repos (`lgit register`), compile locally with TeX Live, lint/initialize repo layouts (`lgit repo init` / `check`), and run safe 3-way Git <-> Overleaf Free sync (powered by [`dylantmoore/overleaf-cli`](https://github.com/dylantmoore/overleaf-cli)).
2. **MCP Server (`FastMCP`, 55 tools)**: Serves Streamable HTTP (`/mcp`, `/mcp/http`), SSE (`/mcp/sse`), and `stdio` so AI agents (Claude Code, Antigravity, Codex) can read/write `.tex`/`.bib`, compile locally, check repo layout, commit/push to GitHub, and sync with Overleaf.
3. **Web IDE & Sync Dashboard (`FastAPI` + `WebSocket`, 7 Tabs)**: LaTeX IDE + live PDF preview, 3-Way Git & Overleaf Sync Monitor, MCP Playground, Visual Reference Manager (Google/Semantic Scholar), AI Sessions & Live Model Pool, PaperOrchestra / Skills / Reviewer Revision Matrix, and NotebookLM 3-Pane Studio.

> **Documentation:**
> - System architecture (Vietnamese): [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
> - Full User Guide (Vietnamese, with screenshots & CLI reference): [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)
> - Standard Paper & Thesis Repository Layout (Vietnamese): [`docs/PROJECT_LAYOUT.md`](docs/PROJECT_LAYOUT.md)
> - Instructions for AI agents writing papers: [`AGENT.md`](AGENT.md)

---

## 1. Install (inside a Fedora Toolbx)

Download `leafgit-<version>-1.noarch.rpm` from the latest [GitHub Release](https://github.com/Duy-Huan/leafgit/releases) and install it **inside the toolbox** your agents use (e.g. `ai-agents`). Nothing is installed on the host.

```bash
toolbox enter ai-agents
sudo dnf install ./leafgit-*.noarch.rpm   # pulls TeX Live, git, gh, nodejs, zenity, ...
```

### Coming from 1.5–1.7 (host RPM or container)

1. On the **host**: `leafgit down && sudo dnf remove leafgit` if the old RPM is installed, and `podman rm -f leafgit` for a container started by hand (it holds port 8765). The 1.7.0 **Update** button cannot reach this version: it fails at the image download and installs nothing.
2. In the **toolbox**: remove the old links if you made them, `sudo rm -f /usr/local/bin/lgit /usr/local/bin/leafgit` (the RPM removes those that point to `/run/host`), then install as above.
3. Register your repos again with `lgit register` and sign in again. Old named volumes (`leafgit-papers`, `leafgit-config`, `leafgit-overleaf`) are left alone; copy your papers out before deleting them.

## 2. Use

```bash
lgit up              # Web UI http://127.0.0.1:8765 and MCP /mcp, in the background, localhost only
lgit info            # version and server state
lgit logs -f
lgit down
cd ~/papers/my-paper
lgit register --name my-paper --overleaf-id <OVERLEAF_PROJECT_ID>
lgit ps              # projects, branch, changes, Overleaf link
lgit link overleaf -p my-paper     # pick the existing project; the choice is locked
lgit link notebooklm -p my-paper
lgit unregister      # forget it; files are untouched
```

There is no autostart: run `lgit up` again after a reboot. The toolbox sees the same paths as the host (`/home`, `/mnt`, `/run/media`), so nothing needs mounting.

> A toolbox is **not** a sandbox. The Web IDE, its terminal and LaTeX compiles can access everything your user can.

### Update

**⚙ Settings → Updates** shows a dot when a newer release exists. In a toolbox terminal run `lgit update`: it downloads the RPM, checks its sha256, runs `sudo dnf install` and restarts the server.

### Uninstall

```bash
lgit down
/usr/share/leafgit/global-skills/install-global-skills.sh --uninstall   # only if you installed the skills
sudo dnf remove leafgit            # also removes the packages that came with it
```

dnf never touches your home folder. To drop LeafGit's settings and sign-ins too: `rm -rf ~/.config/leafgit ~/.local/share/leafgit ~/.config/overleaf-cli`. Your `gh` sign-in, Git configuration and paper repos stay.

## 3. Sign In (GitHub, Overleaf, NotebookLM)

Open **⚙ Settings → Accounts** in the Web UI:

- **GitHub:** `gh auth login` only (no Personal Access Tokens). It is your own `gh` session, so if `gh` is already signed in there is nothing to do. Otherwise click **Sign in with Firefox** or run `lgit auth github`.
- **Overleaf & NotebookLM:** **Sign in with Firefox** opens the host's Firefox with LeafGit's own profile (`~/.local/share/leafgit/firefox`) and keeps the session once it works. An Overleaf `overleaf_session2` cookie can also be pasted, or given to `lgit auth overleaf --cookie "..."`.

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

`lgit mcp-config` prints these:

```bash
claude mcp add leafgit -- lgit mcp        # stdio, no server needed
```

```json
{"mcpServers": {"leafgit": {"command": "lgit", "args": ["mcp"]}}}
```

While `lgit up` runs, HTTP also works: `http://127.0.0.1:8765/mcp?agent=<name>`.

---

## Global Paper Skills

`global-skills/` holds six skills that raise the quality of agent-written papers: workflow order, prose, facts and citations, figures and tables, adversarial review, and release safety. Install them for Claude Code, agy, Orca and Hermes Agent, then verify:

```bash
global-skills/install-global-skills.sh          # copies to ~/.agents/global-skills and links each agent
global-skills/verify_global_skills.py           # frontmatter, copies, links (needs PyYAML)
global-skills/verify_global_skills.py --live    # also asks the claude and agy CLIs (uses a little quota)
```

## 6. Local Development & Testing

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
ruff format --check .
mypy leafgit
pytest                              # 100% coverage of leafgit/
lgit ui                             # dev server on http://127.0.0.1:8765

NFPM=/path/to/nfpm packaging/build_rpm.sh   # dist/leafgit-<version>-1.noarch.rpm
```
