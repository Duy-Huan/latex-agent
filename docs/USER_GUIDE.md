# LeafGit v1.4.2 — Complete User Guide (Web UI & CLI)

This guide explains in detail how to use **LeafGit**, a local-first platform for writing and reviewing scientific LaTeX papers that brings together: an **RPM package installed in a Fedora Toolbx** (`lgit` / `leafgit`), the **Google NotebookLM (`notebooklm-py`) Grounded Research Bridge** (each paper is bound 1-1 to its own NotebookLM notebook, arXiv/DOI URLs from `refs.bib` & `.paper_materials/` are synced automatically, cited knowledge lookup + Local Q&A Cache), **Real-Time Minor-Segment Git Diff & Per-Hunk Revert**, the **Unified Auth Manager (`🔐 Accounts`)**, **Overleaf AI-Mode (Pinpoint Selection Edit + PDF.js TextLayer + Reverse SyncTeX + Hard Scope Lock)**, **Two-Tier Skills (`🔒 Core MCP Skills` + `🧩 Repo Custom Skills`)**, the **Deep `/leafgit-revise` Multi-Reviewer Revision & Experiment-Gap Engine**, a **Dual-Mode MCP Server (61 tools)** over Streamable HTTP / SSE / `stdio`, the **Thin CLI Chatbot Shell** interface + **⚡ Live Agent Processes** panel, standard layout checks (`lgit repo init` / `lgit repo check`), and the standard **Google Research PaperOrchestra** workflow.

---

## Quick start

> Full system architecture: [`ARCHITECTURE.md`](ARCHITECTURE.md). Standard directory tree: [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md). Detailed installation: [section 3](#installing-in-a-toolbx).

### Once per machine

```bash
toolbox enter ai-agents                   # the toolbox with claude, agy
sudo dnf install ./leafgit-*.noarch.rpm
lgit up                                   # Web UI: http://127.0.0.1:8765
```

Open the Web UI → **Accounts** → **Sign in with Firefox** for GitHub, Overleaf and NotebookLM. Connect agents with the configuration that `lgit mcp-config` prints. After a reboot, run `lgit up` again.

### Once per paper

Create the Overleaf project (and the notebook, if you use one) by hand first, then:

```bash
cd ~/papers/my-paper
lgit repo init --title "Paper title"  # thesis: add --type thesis
lgit register --name my-paper
lgit link overleaf -p my-paper        # pick from the list, locks itself
lgit link notebooklm -p my-paper      # optional
lgit ps                               # check: ok, right project name, (locked)
```

### Daily

```bash
lgit ps                          # which papers exist, which ones changed
lgit sync -p my-paper            # before writing: get the changes from Overleaf
#   ... write in the Web UI or your own editor, or ask an agent ...
lgit repo check -p my-paper      # check the layout
lgit compile -p my-paper
lgit sync -p my-paper            # after writing: send to GitHub and Overleaf
```

When you hand work to `claude` / `agy`, name the project (`-p my-paper`) and ask it to read `AGENT.md`.

### Reading the sync result

| Message | Meaning | What to do |
|---|---|---|
| `3-way synced: ...` | Done | Nothing |
| `Merge conflict in: <file>` | Both sides changed the same place; your file is untouched | `git merge --allow-unrelated-histories leafgit/overleaf-remote`, fix, commit, `sync` again |
| `edited on Overleaf during the sync ...` | Someone is typing continuously | Wait, then `sync` again |
| `CONFLICT, changed on Overleaf and not overwritten` | A Git-ignored figure changed on Overleaf | To take theirs: delete the local file, then `sync`. To keep yours: `lgit push --force` |
| `git-ignored here but on Overleaf` | A secret or draft file already made it to Overleaf | Delete it by hand on Overleaf |
| `not synced (do it on Overleaf)` | LeafGit could not send that file | Do it by hand, then `sync` again |
| `too large for Overleaf (2 MB)` | The document is too large | Split the file |

---

## 1. Standard structure of a paper repository

Every paper (or thesis) repo keeps **research materials, project data & AI configuration** (stored on GitHub only) completely separate from the **LaTeX source** (synced both ways with Overleaf). The full specification (both the paper and thesis trees, the sync table and every `lgit repo check` rule) is in **[`docs/PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md)**.

```text
paper-repo/
├── .claude/                        # GitHub only — /leafgit-remote slash command & hooks
│   ├── commands/leafgit-remote.md  # /leafgit-remote command, keeps Claude Web & LeafGit in step
│   └── settings.local.json         # Standard Claude Code hooks (UserPromptSubmit, Stop, PreCompact)
├── .paper_materials/               # GitHub only — materials for PaperOrchestra & AI agents
│   ├── 01_idea_summary.md          # (I) Idea & main contributions
│   ├── 02_experimental_logs/       # (E) CSV results, JSON metrics, PyTorch/MATLAB training logs
│   ├── 03_latex_template/          # (T) Original conference/journal template
│   ├── 04_conference_guideline.md  # (G) Page limit, Double-Blind, IEEE/ACM format
│   ├── agent_sessions/             # Zero-conflict session history (records/*.json) + active_remotes.json + hooks
│   ├── reviews/                    # Multi-round reviews (round_1_stanford.md, round_2_ieee.md) + 4-column matrix
│   ├── orchestra_state.json        # State of the 5 PaperOrchestra steps & AgentReview history
│   └── bib_knowledge.json          # Cached Semantic Scholar / Crossref metadata / extracted PDF text
├── others/                         # GitHub only — all other project data, scripts, notebooks, slides
│   ├── data/                       # Raw data / result tables (created by `lgit repo init`)
│   └── <purpose>/                  # Organize freely by purpose (scripts/, slides/, notes/, ...)
├── skills/                         # GitHub only — mandatory writing & figure rules for the AI
│   ├── ieee_conference.md
│   ├── acm_sigconf.md
│   ├── thesis_monograph.md
│   ├── tikz_diagram.md
│   └── leafgit_remote.md
├── images/                         # Synced to Overleaf — images, standalone TikZ .tex files + compiled .pdf
├── main.tex                        # Main LaTeX source, synced to Overleaf
├── sections/                       # Paper content sections (a thesis uses frontmatter/ & chapters/)
├── refs.bib                        # Normalized citation database
└── AGENT.md / AGENTS.md / CLAUDE.md# GitHub only — operating instructions for AI agents (not pushed to Overleaf)
```

**Core sync rules:**
- Files ignored by Git (`.gitignore`) **never** go to Overleaf — the only exception is **PDF figures embedded with `\includegraphics`**.
- `others/`, `.paper_materials/`, `skills/`, `.claude/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` **never** go to Overleaf; all of them (except files in `.gitignore`) go to **GitHub**.

---

## ⚙ Settings and updates

The **⚙** button on the top bar collects all configuration:

| Item | Content |
|---|---|
| Accounts | Sign in to GitHub, Overleaf, NotebookLM (the **Accounts** button opens this item directly) |
| Active paper | Pick and lock the Overleaf project / notebook |
| Projects | Register, or **Open Project…** |
| Auto-sync | Daemon interval and on/off |
| Agents | Machine name, role, MCP configuration to copy |
| Appearance | Light / dark |
| Updates | Running version, latest release, **Check now** |

**Updating:** the Web UI asks GitHub at most once a day; when there is a new release, the ⚙ button shows a yellow dot. In the toolbox terminal, run `lgit update`: it downloads the RPM, checks the sha256, calls `sudo dnf install` (asks for the toolbox password) and restarts the server. `lgit update --check` only looks.

**TeX Live:** the version is not pinned. `lgit update` also upgrades the toolbox's `texlive*` packages to the latest ones Fedora has released (`--no-tex` to skip), and Settings → Updates tells you when packages are waiting. A newer TeX Live year only arrives with a newer Fedora toolbox. After an update your paper's layout may differ: compile and look it over before submitting.

## 2. Detailed guide to the Web UI (7 tabs)

- Start with `lgit up` and open **`http://127.0.0.1:8765`** (MCP over HTTP at `/mcp`). Stop with `lgit down`, read logs with `lgit logs -f`.
- To run in the foreground (during development): `lgit ui`.

#### Layout: left navigation bar, file tree, view modes

- **Left bar (rail):** replaces the old row of tabs along the top. Each item is an icon; hover to see its name. Related tabs are grouped into 4 items: **IDE**, **Git & Sync**, **Research** (References, NotebookLM), **Agents** (Sessions, Orchestra, Issues, Memory, MCP). A grouped item opens a small menu on the right; press `Esc` or click outside to close it.
- **Show/hide the left bar:** the ☰ button in the top left corner, or `Ctrl+\`.
- **File tree (IDE):** drag the vertical bar between the file tree and the editor to change the width; the **Files** button on the IDE toolbar or `Ctrl+B` shows/hides it.
- **Overleaf-style view modes:** the **LaTeX | Both | PDF** button group at the right of the IDE toolbar: editor only, split (drag the middle bar to change the ratio), or PDF only. PDF zoom, compile and the other buttons keep working.
- The file tree width, split ratio, view mode and shown/hidden state are remembered per browser (localStorage); if the browser blocks storage the layout still works, it is just not remembered.

---

### Tab 1: LaTeX IDE & Live PDF Viewer (`1. LaTeX IDE`)

Edit `.tex` and `.bib` files directly, compile them at once with `pdflatex` / `xelatex` / `lualatex` on your own machine (`Ctrl+S`), view the PDF with PDF.js, search/replace across the project the way Overleaf does, and see compile diagnostics line by line. The **Open Project…** button opens a folder picker to register a repo.

#### 1.1. CodeMirror editor & live PDF
![Tab 1: LaTeX IDE and live PDF viewer](screenshots/leafgit_ide_pdf.png)

#### 1.2. Project-wide search, grep & replace (`Find / Grep / Replace`)
Press the magnifier icon (`Find/Grep`) on the toolbar to search for a string in all `.tex` / `.bib` files, or to replace quickly in the open file.
![Overleaf-style project search and replace](screenshots/leafgit_find_grep.png)

#### 1.3. Visual compile diagnostics (`Compile Diagnostics`)
When there is an undefined macro or a LaTeX syntax error, the system parses the `pdflatex` log and reports the exact failing line right below the editor.
![Visual LaTeX compile diagnostics](screenshots/leafgit_compile_error.png)

#### 1.4. TikZ editor with preview (`📐 TikZ`)
The `📐 TikZ` button on the editor bar opens a window for editing the TikZ figures of the open `.tex` file.

- LeafGit finds the `tikzpicture`, `tikzcd` and pgfplots blocks (blocks inside `%` comment lines are ignored). The block under the cursor is preselected; choose `+ New block at cursor` to draw a new block from a template.
- Edit the code in the left pane; about 0.7 seconds after you stop typing, the block is compiled on its own with TeX Live (`pdflatex`, shell-escape off, at most 30 seconds) and the image appears in the right pane. LaTeX errors show right below the image, and the last good image is kept. The document's `\usetikzlibrary` / `\usepgfplotslibrary` lines are reused for the preview.
- The row of buttons on top is a set of templates: rectangle/circle nodes, arrows, curves, grid, axes, `tikzcd`, pgfplots. Click one to add its code in the right place (before `\end{tikzpicture}`).
- `Replace block in document` replaces the old block in place (if the block has changed in the editor, it says so and writes nothing); `Insert into document` inserts a new block at the cursor. Inserting only changes the editor content; you still save and compile as usual.
#### 1.4. LaTeX Workshop-style features (small bar below the file name)
- **☰ Outline**: opens a pane to the right of the editor listing sections, figures, tables and labels (filter by Sections / Figures / Labels / All); click a line to jump to that file and line. The outline reads the saved file; press ↻ after saving.
- **Problems** (pane below the PDF): after each compile, it reads the `.log` and lists errors, warnings and overfull boxes with `file:line`; filter with the buttons and click a line to jump to the source. The same data is available from the CLI with `lgit latex problems` (exit code 1 if there are errors).
- **⇄ PDF** (or `Ctrl+Alt+J`): finds the line under the cursor in the PDF (SyncTeX) and highlights it for a few seconds. The other direction: double-click the PDF to jump back to the source. A machine without `synctex`, or a paper that was never compiled, only gets a message with the reason; the other features still work.
- **Completion as you type**: type `\` for commands, `\begin{` for environments, `\ref{` for labels and `\cite{` for keys from the project's `.bib` (`Ctrl+Space` to call it again). This needs the CodeMirror library to load from the CDN; without a network the editor still works but has no completion.
- **Words: N**: word count of the text (math, commands, citations and comments excluded); hover to see it per file, click to see it in a message. CLI: `lgit latex wordcount`.
- **Auto-compile** (off by default): when on, 2 seconds after you stop typing, LeafGit saves and compiles as `Ctrl+S` does.
- Agents can read the same data through MCP: `latex_outline`, `latex_problems`, `latex_word_count` (read-only).

---

### Tab 2: Git monitoring & Overleaf sync (`2. Git & Sync`)

Shows a visual **Git Diff**, the commit history tree (**GitTree**), the state of the 3-way sync (**3-Way Sync**, which never overwrites data away), the **Worktree Parity** comparison between local Git and Overleaf, and a real-time WebSocket event stream (`Event Log`). The **GitHub Commit & Push** card lists the changed files (one checkbox per file, all checked by default): type a commit message, then press **Commit** (commit only), **Commit & Push** (commit, then push to GitHub) or **Push (N)** (push the N commits not yet on GitHub). The Push button is disabled when there is no `origin` or nothing left to push. If the commit succeeds but the push fails, the commit is kept and the message states the reason. Push never uses `--force` and does not touch Overleaf (use **Sync** for Overleaf).

At the bottom of the tab is the **LeafGit for VS Code** card: download the `.vsix` package from this very server (`/api/vscode/extension.vsix`), install it with `code --install-extension <name>.vsix`, then press the **open in VS Code** link (`vscode://leafgit.leafgit/open?server=...`) so the extension uses this server's address (VS Code asks for confirmation before changing it).

![Tab 2: Git Diff monitoring, GitTree and WebSocket Event Log](screenshots/leafgit_git_sync.png)

#### VS Code extension (`vscode-extension/`)

The extension is a fourth front end on the same running server (`lgit up`); it **only calls the server's HTTP API** and never talks to Overleaf or GitHub directly.

- The **LeafGit** sidebar has 5 views: **Project files** (file tree at any branch, tag or commit; opens read-only), **Changes** (files that differ from HEAD, opens a diff; Commit button), **History** (each commit lists its changed files and opens a diff against the parent commit), **Branches** (switch branch, create branch) and **GitHub** (repo, issues, pull requests through the `gh` signed in on the server).
- Commands: `LeafGit: Sync now` (dry run first, then asks for confirmation), `Compile`, `Open PDF`, `New GitHub issue`, `New GitHub pull request`.
- Setting `leafgit.serverUrl` (default `http://127.0.0.1:8765`). If the server sets `LEAFGIT_AUTH_TOKEN`, run `LeafGit: Set server token`: the token is kept in VS Code's SecretStorage.
- Switching branches, committing and creating issues/PRs all ask through a confirmation dialog. There are **no** actions to discard changes, delete files/branches, `push --force`, link/unlock Overleaf or manage servers.
- Server on the PC, VS Code on the laptop: use `lgit connect <name>`, then point `leafgit.serverUrl` at the relay's port.
- Package the `.vsix` yourself (no network needed): `curl -o leafgit.vsix http://127.0.0.1:8765/api/vscode/extension.vsix`, or `npx @vscode/vsce package` in `vscode-extension/` if you prefer vsce.

---

### Tab 3: MCP server testing (`3. MCP`)

Lists all **61 official MCP tools** that LeafGit provides to AI agents (`list_projects`, `check_repo_layout`, `init_repo_layout`, `git_status_and_diff`, `write_latex_file`, `compile_project`, `create_and_compile_tikz_figure`, `apply_reviewer_revision`, `orchestra_get_stage_prompt`, `read_cited_paper`, `notebooklm_query`, ...). You can pick any tool, pass JSON arguments and run it right in the browser, and copy the connection configuration for `claude`, `agy` and `codex`.

![Tab 3: MCP Server Inspector and Playground](screenshots/leafgit_mcp_server.png)

---

### Tab 4: Visual reference management (`4. Refs`)

Manages the whole `refs.bib` file as visual cards:
- **Google Scholar BibTeX search & sync:** search for and normalize the original BibTeX string from Google Scholar's `Cite -> BibTeX` button.
- **One-click links:** click straight through to **Google Scholar**, **DOI**, or the **Open Access PDF**.
- **Enrich with Semantic Scholar & Read Paper:** enrich metadata (abstract, TLDR, citation count) and extract the text of the original paper PDF with `pypdf`, so the AI can read it carefully before writing the *Introduction* / *Related Work*.
- **Verify Citations:** check every `\cite{...}` in all `.tex` files against `refs.bib` to find missing or unused citations.

![Tab 4: BibTeX reference manager and Google Scholar](screenshots/leafgit_references_bib.png)

---

### Tab 5: AI chat interface in the style of Claude Web & Gemini Web (`5. AI Sessions`)

A full-screen conversation experience designed after **Claude Web & Gemini Web**, dedicated to writing scientific papers:
- **Left sidebar:** the **+ New Chat Session** button, the list of recent conversations (marked with a terracotta dot for **Claude** and a cyan dot for **Antigravity**), the **Remote Web Sessions** group (`✦ Claude Web` & `◈ Antigravity`), and a button that quickly copies the MCP configuration (`?agent=claude`, `?agent=agy`).
- **Central conversation pane (`max-w-3xl`):**
  - Quick agent selection (`Claude CLI` / `Antigravity`), **Open in Claude Web ↗** / **Open in Antigravity Web ↗** buttons, the commit **Git Diff**, and a collapsible accordion of the MCP tools that were called.
  - **Multimodal Composer:** supports **pasting screenshots with `Ctrl+V`**, **drag and drop** of files or the **`+ Attach` / `🖼 Image`** buttons (PNG, JPG, PDF, CSV, `.tex`, `.bib`, `.md`), and quick selection of the mandatory `Skill` (`ieee_conference`, `tikz_diagram`, ...). Every attachment is saved to `.paper_materials/chat_attachments/` (kept away from Overleaf) and forwarded as `@path` into the PTY CLI while a terminal is connected.
  - **Remote Web Session:** the **Connect Remote Web Session** modal supports `/remote-control` into **Claude Web** (`https://claude.ai/code/...`) or **Antigravity Web** (`https://antigravity.google/...`), captures the URL from the PTY and pins a quick-open button at the top of the chat session.
- **CLI Terminal drawer (`xterm.js` PTY on the right):** show/hide it with the `⌘ CLI Terminal` button, run `claude`, `agy`, `shell` directly, send `/remote` quickly, **Detach** (keeps the session alive in the background for `/remote-control`), and **Kill**.

![Tab 5: Claude Web and Gemini Web style chat with image attachment and PTY](screenshots/leafgit_ai_sessions_pty.png)

#### 5.1. Real-time Live Model Pool (Claude · Antigravity · OpenAI Codex)
Click the model name button on the title bar to open the **Live Model Pool**, then press **↻ Sync Live** to query the newest model list from each provider in real time:
- **✦ Claude:** queries the **Anthropic Models API** directly (`GET /v1/models` with `ANTHROPIC_API_KEY`).
- **◈ Antigravity:** queries in this order: **Antigravity Models API** (`ANTIGRAVITY_MODELS_URL`) -> local CLI **`agy models --json`** -> configuration file `~/.config/agy/models.json`.
- **⬡ OpenAI Codex:** queries the **OpenAI Models API** directly (`GET /v1/models` with `OPENAI_API_KEY`).
- Results are cached for 5 minutes, and the status of the live source (`anthropic_api`, `agy_cli`, `openai_api`, or `offline_default`) is shown at the bottom of the popover.

![Real-time Live Model Pool for Claude, Antigravity and OpenAI Codex](screenshots/leafgit_model_pool.png)

#### 5.2. One long-lived session in the Claude style (Living Context Summary, `/compact` & Pinned Files)
Open the **Context** tab in the right drawer (or press `Ctrl+K` -> *Compact Active AI Session Context*) to work in **one single session for the whole time you write the paper**:
- **Context Window Meter:** shows how much context is in use (`k / 200k`) and how many times it was compacted.
- **⚡ Compact Context:** compacts old history into a collapsed **`⚡ Context Compacted · Summary preserved`** card inside the conversation, saving tokens while keeping the important decisions.
- **Pinned Context Files (`@file`):** pins `main.tex`, `skills/ieee_conference.md`, `.paper_materials/01_idea_summary.md` into the living context (synced through 3 MCP tools: `get_session_context`, `compact_session_context`, `update_session_pins`).

![Claude session Context Summary, Pinned Files and Compaction Divider](screenshots/leafgit_claude_session_context.png)

---

### Tab 6: PaperOrchestra workflow, Skills & Review Matrix (`6. Orchestra`)

The control board for the whole life cycle of academic paper writing:
- **5-step PaperOrchestra progress bar:** `0. Materials` -> `1. Outline Agent` -> `2-3. Plot & Lit` -> `4. Writing Agent` -> `5. AgentReview` (creates a Git checkpoint and **Auto-Rollback** if the review score shows `degradation`, keeping `.paper_materials/`, `.leafgit/` and `others/` intact).
- **`.paper_materials/` store (kept away from Overleaf):** upload CSV/JSON experiment logs, templates and guidelines, or edit Markdown directly in the Web UI.
- **JSON Outline editor & AgentReview:** review the paper's outline structure and follow the score history across internal review rounds.
- **Writing & TikZ figure skills (`skills/`):** manage and edit directly the mandatory rule files (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`) that the AI must read before writing or drawing figures into `images/`.
- **Reviews & 4-column response matrix (`.paper_materials/reviews/`):** shows each review round (`round_1_stanford.md`, `round_2_ieee_tgrs.md`) as a 4-column table: **Reviewer comment | Severity (Major/Minor) | File/line changed | Response**.

![Tab 6: PaperOrchestra, material store, Skills and 4-column Review Matrix](screenshots/leafgit_paper_orchestra.png)

---

### Tab 7: Google NotebookLM 3-Pane Studio (`NotebookLM`)

An interface modelled directly on the **Google NotebookLM Web UI (3 columns: Sources | Chat | Studio)**, bound 1-1 to each paper repo and synced in real time over WebSocket (`/ws/events`) when Claude / Agy / Codex calls the MCP tool `notebooklm_query`:
- **Left column (`Sources`):** binds a notebook 1-1 by an ID that already exists in your account and locks it afterwards (`notebooklm_config.json`); press **`+ Add source`** (arXiv/DOI/PDF URL or `.paper_materials/`), **`↻ Sync refs.bib`** extracts links from `*.bib` and removes duplicates, and tick the sources to sync.
- **Middle column (`Chat`):** a notebook overview card with 3 buttons that suggest research questions (`Compare baselines & metrics`, `Identify research gaps`, `Extract equations & notation`), a question-and-answer stream with source citations, `cached` / `live` labels, **`📌 Save to Studio Note`** / **`📋 Copy`** buttons, and a floating pill-shaped input (`Start typing...` + source counter + round `↑` send button).
- **Answer formatting** (NotebookLM, AI chat, Studio Notes): `#`–`######` headings, **bold**, *italic*, ~~strikethrough~~, nested and numbered lists, `[ ]`/`[x]` task lists, tables with column alignment, `>` quotes, horizontal rules, links (http/https only), code blocks with a language label and a **Copy** button, `$…$` and `$$…$$` formulas (KaTeX), and file names in backticks such as `main.tex` become buttons that open the file in the IDE. All content is HTML-escaped before it is shown.
- **Asking and waiting:** a question is sent at once: the input is cleared and the question appears in the chat pane right away, with three blinking dots while NotebookLM reads the sources. You can send several more; they are answered in turn. A failed question shows the reason and a **Try again** button.
- **Right column (`Studio`):** 4 synthesis task tiles (`Briefing Doc`, `Baseline Matrix`, `Reviewer FAQ`, `Study Outline`) + a **Studio Notes** area stored durably in `.paper_materials/notebooklm_studio_notes.json` (create with `+ Add note`, save from a chat answer, delete quickly).

![Tab 7: Google NotebookLM 3-Pane Studio (Sources, Chat, Studio) synced in real time](screenshots/leafgit_notebooklm_studio.png)

---

## 3. Complete CLI handbook (`leafgit` & `lgit`)

Everything in the Web UI has a matching CLI command through `lgit` (`leafgit` is another name for the same command).

### Installing in a Toolbx

Download `leafgit-<version>-1.noarch.rpm` from **GitHub Releases** and install it **inside** the agents' toolbox. Nothing is installed on the host.

```bash
toolbox enter ai-agents
sudo dnf install ./leafgit-*.noarch.rpm
```

- **Server:** `lgit up [--port N]`, `lgit down` (waits for a running sync), `lgit info` (versions of LeafGit, TeX Live, plugins, tools, agents; also visible in **Settings → Info**), `lgit logs [-f]`. It listens on `127.0.0.1` only. It does not start by itself at boot.
- **Paths:** the toolbox sees `/home`, `/mnt`, `/run/media` the same way the host does, so nothing needs mounting.
- **Isolation:** a toolbox is **not a sandbox**. The Web IDE, the terminal and LaTeX compiles have all the rights of your user.
- **Signing in (`🔐 Accounts`):**
  - **GitHub:** only through `gh auth login` (it uses your own `gh` session). Press **Sign in with Firefox** or run `lgit auth github` (`--logout` signs out, from `gh` too).
  - **Overleaf & NotebookLM:** **Sign in with Firefox** opens the host's Firefox with a separate profile (`~/.local/share/leafgit/firefox`). For Overleaf you can also paste the `overleaf_session2` cookie.
- **Uninstalling:**
  ```bash
  lgit down
  /usr/share/leafgit/global-skills/install-global-skills.sh --uninstall   # if you installed the skills
  sudo dnf remove leafgit        # also removes the packages that came with it
  ```
  dnf does not touch your home. To delete the configuration and sign-in sessions too: `rm -rf ~/.config/leafgit ~/.local/share/leafgit ~/.config/overleaf-cli`.

### 3.1. Signing in, registering & managing projects

| CLI command | Function & options |
|---|---|
| `lgit register [PATH] [--name N] [--overleaf-id ID]` | Register the Git repo containing this folder with LeafGit. |
| `lgit unregister [PATH]` | Remove the project from LeafGit (deletes no files). |
| `lgit ps [--json]` | List all registered projects the way `podman ps` does: name (`*` is the selected project), status (`ok`\|`missing`\|`no git`), Git branch, number of changed files, Overleaf link status, path. Use `--json` for scripts/AI agents. |
| `lgit auth status` | Show the GitHub (`gh`) and Overleaf sign-in status (sensitive values hidden). |
| `lgit auth github [--logout]` | Sign in to GitHub with `gh auth login` (device flow) so Git shares it, or sign out with `--logout`. |
| `lgit plugin list` / `update [name]` / `reset <name>` | Show, update the `overleaf` and `notebooklm` plugins from their upstream projects (asks before installing), or go back to the bundled version. |
| `lgit --version` (`-V`) | Show the LeafGit version in use. |
| `lgit auth overleaf` / `lgit auth notebooklm` | Open Firefox for you to sign in, and save the session once it works. |
| `lgit auth overleaf --cookie "<cookie>"` | Save the `overleaf_session2` cookie and update the Overleaf connection status. |
| `lgit login --cookie "<overleaf_session2>"` | Authenticate `overleaf-cli` directly with an Overleaf Free session cookie. |
| `lgit project add <name> <path> --overleaf-id <id> [--main-tex main.tex] [--engine pdflatex]` | Register a project directly into the registry. |
| `lgit project list` | List all registered LaTeX projects and the active one. |
| `lgit project use <name>` | Switch the working project. |
| `lgit project remove <name>` | Remove a project from LeafGit's registry (deletes no files on disk). |
| `lgit status` | Show the open project, the Git working tree status and the health of the Overleaf session. |

#### Picking and locking the Overleaf project / NotebookLM notebook

After signing in, you pick for each paper a project and notebook that **already exist**. LeafGit never creates new ones, and only accepts IDs that exist in your account.

| Command | What it does |
|---|---|
| `lgit overleaf list [--json]` | List Overleaf projects, with the paper using each one |
| `lgit nlm list [--json]` | List NotebookLM notebooks, with the paper using each one |
| `lgit link overleaf [ID] [-p <name>]` | Pick from the list (or give an ID), link and **lock** |
| `lgit link notebooklm [ID] [-p <name>]` | Same, for a notebook |
| `lgit unlock overleaf\|notebooklm [-p <name>]` | Unlock (you must retype the paper name) to switch to another one |
| `lgit ps` | See which project/notebook each paper is bound to, and whether it is locked |

In the Web UI: open **⚙ Settings → Active paper**, section **Links of the active paper**, pick, then press **Link & lock**.

- `link` and `unlock` need a real terminal, so an agent's non-interactive shell cannot run them. Agents also no longer have the `notebooklm_bind` MCP tool.
- The lock is a guard against mistakes, **not** access control: a process that can write your files can still edit the configuration. LeafGit also cannot stop an agent from creating a project with some other tool outside it.
- The notebook link is stored in the repo (`.paper_materials/notebooklm_config.json`), so it follows Git to other machines. The Overleaf link is stored per machine.
- Switching to a different Overleaf project drops the old sync history: the first `sync` reports conflicts for files that differ on the two sides.

### 3.2. Compiling, 3-way sync Git <-> Overleaf & monitoring

| CLI command | Function & options |
|---|---|
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex\|latexmk] [--clean]` | Compile the LaTeX project locally with TeX Live; `--clean` removes old build files (`.aux`, `.bbl`...) and compiles from scratch. |
| `lgit clean [-p <project>]` | Remove build files (cache) without compiling, like Overleaf's "Clear cache". |
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex\|latexmk]` | Compile the LaTeX project locally with TeX Live. |
| `lgit latex outline\|problems\|wordcount [-p <project>]` | Outline (sections, figures, tables, labels), errors/warnings of the last compile, word count. |
| `lgit pull [-p <project>] [--no-backup]` | Back up with local Git automatically, then pull the latest version from Overleaf (keeps `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` and files in `.gitignore`). |
| `lgit git commit [file...] -m "<msg>" [--push] [-p <project>]` | Commit locally only (sends nothing to Overleaf). With `file...`, commits only those files and leaves the rest. `--push` also pushes the branch to GitHub. Reports how many commits are not yet on GitHub. |
| `lgit git push [-p <project>]` | Push the current branch to `origin` (`push -u`, never `--force`, never asks for a password). Refuses when HEAD is detached or there is no `origin`; passwords in the URL are masked in error messages. `lgit status` shows how many commits need pushing/pulling. |
| `lgit push [-p <project>] [-m "<msg>"] [--no-github] [--force]` | Commit local changes, push to GitHub and push the LaTeX files (with the PDF figures that are `\includegraphics`'d) to Overleaf; skips files in `.gitignore`, `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`. Files edited/deleted on Overleaf are left as they are and reported (run `lgit sync`; `--force` to overwrite). Text files > 2 MB are skipped and named. |
| `lgit sync [-p <project>] [-d 3way\|pull\|push\|both] [-m "<msg>"] [--dry-run] [--no-github]` | Safe two-way sync between GitHub and Overleaf using a **3-way Git merge**. |
| `lgit export-zip [-o <file.zip>] [-p <project>]` | Pack sources and figures into a zip to upload to Overleaf by hand (without `others/`, agent notes, Git-ignored files, hidden files). Saved to `~/Downloads` by default. |
| `lgit daemon [-i <seconds>] [--once] [--no-github]` | Run the Auto-Sync Daemon in the background (every 300 seconds by default). |
| `lgit monitor [-p <project>] [-n <event_count>]` | Show a dashboard in the terminal with sync status, the Worktree Parity comparison and the GitTree graph. |

#### What is not sent to Overleaf

- **Git-ignored files** (`.gitignore`, `.git/info/exclude`) that are not tracked are never `push`/`sync`'d to Overleaf. Tracked files (including those added with `git add -f`) are still sent.
- **Exception:** PDF figures that are `\includegraphics`'d are sent even when ignored, because Overleaf needs them to compile. If the paper needs an ignored `.tex`/data file, track it (`git add -f`).
- **Files that already made it to Overleaf:** LeafGit does not delete them, it only names them (`git-ignored here but on Overleaf`). Delete them by hand on Overleaf and change passwords/tokens if a file held secrets.
- **An ignored PDF figure that someone else replaced on Overleaf:** Git cannot merge it, so every `sync` reports `CONFLICT` and neither side is overwritten. To take theirs: delete the local file, then `lgit sync`. To keep yours: `lgit push --force` (overwrites every blocked file).
- **You are editing on Overleaf during a `sync`/`push`:** LeafGit sends only the words that changed (comments elsewhere are kept), and writes only if the document still matches the copy it just downloaded. If it differs, `sync` downloads again, merges and sends again (at most 2 more times); edits in the same place are reported as a conflict. Images and deletions are checked with a download right before writing, so a gap of a few seconds remains.

### 3.3. Starting the Web UI & MCP server

| CLI command | Function & options |
|---|---|
| `lgit ui [--host 127.0.0.1] [--port 8765]` | Start the Web IDE (7 tabs) and open the MCP Streamable HTTP endpoint (`/mcp`, `/mcp/http`) and SSE (`/mcp/sse`). |
| `lgit mcp` | Start the LeafGit FastMCP server in `stdio` mode. |

### 3.4. BibTeX, Google Scholar & reading the original paper (`lgit bib`)

| CLI command | Function & example |
|---|---|
| `lgit bib list [-b refs.bib] [-p <project>]` | List the `.bib` entries with Google Scholar links. |
| `lgit bib search "<paper title>" [--add] [-b refs.bib]` | Query and fetch the standard BibTeX string from Google Scholar (`Cite -> BibTeX`). |
| `lgit bib normalize [-b refs.bib] [--no-scholar] [-k <key>]` | Sync and normalize the `.bib` file against Google Scholar. |
| `lgit bib enrich [-b refs.bib] [-k <key>]` | Enrich metadata (abstract, TLDR, citation count, open-access PDF) through the official Semantic Scholar API. |
| `lgit bib read <citation_key> [-b refs.bib]` | Read the verified abstract, TLDR and text extracted from the original PDF of the cited paper. |
| `lgit bib verify [-b refs.bib]` | Check every `\cite{...}` in the `.tex` files against `.bib` to avoid invented/missing citations. |

### 3.5. The `.paper_materials/` store & the PaperOrchestra workflow

| CLI command | Function & example |
|---|---|
| `lgit materials import <file> --kind <idea\|experiment\|template\|guideline> [-p <project>]` | Import ideas, experiment logs (CSV/JSON), a LaTeX template or a conference guideline into `.paper_materials/`. |
| `lgit materials list [-k <kind>] [-p <project>]` | List the research materials stored in `.paper_materials/`. |
| `lgit materials remove <kind> <filename> [-p <project>]` | Delete one material file in `.paper_materials/`. |
| `lgit orchestra status [-p <project>]` | Show the progress of the current project through the 5 PaperOrchestra stages. |
| `lgit orchestra prompt <outline\|plotting\|literature\|writing\|refinement>` | Print the official PaperOrchestra prompt for each stage. |
| `lgit orchestra reset [-p <project>]` | Reset the PaperOrchestra workflow state to the `materials` stage. |

### 3.6. Writing & TikZ skills (`lgit skills`) and reviews (`lgit review`)

| CLI command | Function & example |
|---|---|
| `lgit skills init [-p <project>]` | Create the set of 9 default skills (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`, ...) in `<repo>/skills/`. |
| `lgit skills list [-p <project>]` | List all mandatory skills in `<repo>/skills/`. |
| `lgit skills show <skill_name>` | Show the full Markdown instructions of a skill (e.g. `lgit skills show tikz_diagram`). |
| `lgit skills add <skill_name> [-f <file>\|-c <content>]` | Create/update a custom skill of this repo (does not overwrite Core MCP skills). |
| `lgit skills remove <skill_name>` | Delete a custom skill of this repo. |
| `lgit review import <file.md> [--name round_1_stanford.md]` | Load a review file from the Stanford Agentic Reviewer or an IEEE/Scopus journal into `.paper_materials/reviews/`. |
| `lgit review list [-p <project>]` | List the review rounds and the state of the **4-column Point-by-Point Revision Matrix**. |

### Global writing skills (`global-skills/`)

7 skills shared by all projects (6 writing skills plus `/ask`), installed once on the machine that runs the agents (from the LeafGit source):

```bash
global-skills/install-global-skills.sh          # copies to ~/.agents/global-skills and symlinks it for each agent
global-skills/verify_global_skills.py           # checks frontmatter, the installed copy and symlinks (needs PyYAML)
global-skills/verify_global_skills.py --live    # also asks the claude and agy CLIs whether they see the skills (uses a little quota)
```

| Skill | Job |
|---|---|
| `paper-workflow-orchestrator` | Forces writing in 5 steps, loading `proj-*` and the project documents first |
| `academic-prose-guard` | Style, claims backed by numbers, abbreviations, LaTeX notation |
| `fact-and-citation-lock` | Numbers match the data, no invented citations, math typesetting |
| `latex-figure-craft` | Floats, captions, booktabs, vector figures, font sizes |
| `critical-peer-reviewer` | Review, log/PDF checks, blocks template hacks, writes `.paper_materials/release_gate.md` |
| `git-overleaf-release-guard` | Cleans build files, size limits, anonymization, blocks sync until passed |

Convention: a repo following the LeafGit standard keeps figures in `images/`; a repo that already uses `image/` + `tikz_src/` (or has nothing yet) follows that style. Run the install script again after updating; an old copy that was edited by hand is moved to `~/.agents/global-skills-backup/`.

### 3.7. Standardizing repos, Git LFS & multiple devices (`lgit repo`, `lgit remote`, `lgit bootstrap`, `lgit config`)

| CLI command | Function & example |
|---|---|
| `lgit repo init [PATH] [-p <project>] [--title T] [--type paper\|thesis]` | Create the missing files/folders of the standard tree (`main.tex`, `refs.bib`, `sections/` or `frontmatter/`+`chapters/`, `images/`, `others/data/`, `.paper_materials/`, `skills/`, `.gitignore`); does not overwrite existing files. |
| `lgit repo check [PATH] [-p <project>] [--all] [--strict]` | Check the repo layout, secret files, import paths, files > 2 MB (Overleaf) and files > 50/100 MB without LFS; returns exit code `1` on errors. |
| `lgit repo init-lfs [-p <project>]` | Configure `.gitattributes` for Git LFS automatically for large files in `.paper_materials/` and `others/`. |
| `lgit config [--device home-pc\|laptop] [--role primary\|secondary]` | Set the device name and the Overleaf sync role (the home PC as `primary`, the laptop as `secondary`). |
| `lgit remote list` | List all live `/remote-control` sessions in `.paper_materials/agent_sessions/active_remotes.json`. |
| `lgit remote publish <claude\|agy\|codex> <url> [--model <id>] [--push]` | Publish a `/remote-control` link from the home PC into the GitHub repo so the laptop can open it in one click. |
| `lgit remote open [claude\|agy\|codex] [--pull]` | Pull the newest link from GitHub and print the link of the **Claude Web / Antigravity Web / Codex Web** session running on the home PC. |
| `lgit remote init-hooks [--url http://localhost:8765]` | Install the `/leafgit-remote` slash command + stdlib hook + `.claude/settings.local.json` for the repo. |
| `lgit bootstrap <git_repo_url> [--dir <path>] [--name <name>]` | One command to `git clone`, register the project and hydrate the session history. |

---

### 3.8. Working on a laptop, running on the home PC (SSH)

The PC and the laptop install LeafGit the same way, in a toolbox. Source code, TeX Live, Git, plugins and agents run on the PC; the laptop only shows the interface. The two machines are connected over your own Tailscale or ZeroTier and sign in over SSH with keys.

| Machine | Command | What it does |
|---|---|---|
| PC | `lgit serve on` / `off` | Turn server mode on / off (a token is required) |
| PC | `lgit serve status` | List the missing prerequisites (sshd, linger, tmux); fixes nothing by itself |
| PC | `lgit serve open` | Open the interface on the PC itself |
| Laptop | `lgit connect scan` | Scan for machines on Tailscale / ZeroTier |
| Laptop | `lgit connect add <name>` | Save a server (from the scan list, or `--address`, `--user`) |
| Laptop | `lgit connect <name>` | Open the tunnel and the interface (port 8801 and up) |
| Laptop | `lgit connect list`, `stop <name>`, `remove <name>` | Show, disconnect, delete |

- Run `lgit serve on` from an ordinary terminal, not the terminal inside the Web UI.
- The project name button in the header lists **This machine** and each server. On a server, the header changes colour and shows the machine name. The project selected on a server is shared by everyone who has it open.
- Terminals and agents run in tmux on the PC: closing the laptop lid, losing the network or restarting the server leaves the job running; the PC sleeping or rebooting does not. Over SSH: `tmux -L leafgit ls`, `tmux -L leafgit attach -t <session>`.
- `lgit down` and uninstalling do not end running tmux sessions (`tmux -L leafgit kill-server` ends them).
- If the tunnel drops, the page shows an error and nothing runs on the laptop instead; the tunnel reconnects by itself. After **Disconnect** / `lgit connect stop` it stays disconnected. An SSH key with a passphrase and no ssh-agent cannot reconnect by itself.
- Signing in to Overleaf/NotebookLM while on a server (Settings → Accounts, or `lgit connect login <name> overleaf|notebooklm`): Firefox opens on the laptop with an empty profile that is deleted afterwards; the cookies travel over SSH, are checked and are stored only on the PC. Both machines need the same version.
- Adding a project on a server: leave the path empty, press **Open Project...** and pick the folder (Git repos are marked; for hidden folders, type the path).
- With server mode on, MCP over HTTP on the PC needs `Authorization: Bearer <token>`; MCP over stdio is unchanged.
- Anyone who can SSH into the PC can use it, and the interface has a terminal, so treat that access as shell access.

### 3.9. Creating a new paper (`lgit new`)

`lgit new <name> (--template article|ieee|thesis | --from-overleaf <ID>) [--parent <folder>] [--with-memory|--no-memory]`, or the **+ New Project** button.

- Your own templates in `~/.config/leafgit/templates/<name>/` take precedence over the bundled ones; `@TITLE@` in `.tex` files is replaced with the paper title.
- The first commit is on `main`, work happens on `dev`. Layout: `sections/`, `.paper_materials/`, `others/raw_outputs/`, `images/exp/`; with memory there are also `AGENTS.md` and `.agents/{skills,memory,issues}` (never sent to Overleaf).
- LeafGit does not create an Overleaf project and does not link one by itself. `--from-overleaf` only copies the files; afterwards you run `lgit link overleaf <ID> -p <name>`.
- The `ieee` template leaves the bibliography commented out; uncomment it once you have citations.

### 3.10. Revision tickets (`lgit issue`)

Each comment is a file `.agents/issues/REV-xxx.md`. Keep the three headings in the file as they are.

| Command | What it does |
|---|---|
| `lgit issue list [--status] [--source]` | List |
| `lgit issue new --source … --type … --target "file#L1-L9" [--request --conflicts-with --depends-on]` | Create (`minor-wording`, `major-method`, `new-exp`, `figure`) |
| `lgit issue show <ID> [--diff]` | Details, with a word diff of the fix commit |
| `lgit issue approve <ID>`, `reject <ID> --note …` | Runs only in a terminal |
| `lgit issue export-rebuttal [--with-latexdiff <commit>]` | Produces `response_to_reviewers.tex` (and `manuscript_diff.tex`) |

- Statuses: `open`/`blocked` → `in_progress` → `needs_review` → `resolved`. An agent (MCP `leafgit_issue_*`) can only submit up to `needs_review`.
- A ticket with a conflict is locked until you write its **Revision guidance** section (in the file or in the Issues tab).
- The rebuttal letter takes only the responses of `resolved` tickets; the text is escaped, so LaTeX formulas in a response are printed literally.
- **Issues** tab: filters, a red warning on conflicts, highlight LaTeX lines then press **+ Ticket**, view the diff next to the PDF, **Approve** / **Request Changes**.
- This is a process guard, not a security boundary: an agent with a terminal can still edit the file.

### 3.10b. Chatting with an agent: `/ask`

The agent in the chat (**Sessions** tab) is **not restricted by any permission**: it edits files, runs commands and uses the network like an agent running in a terminal. Every chat turn that edits files shows the diff with an **Undo** button to go back.

- Type normally: the agent does what you ask (edit, build, find bugs...).
- `/ask <question>`: the AI only answers and edits no file. The `ask` skill is part of the global skills (section 3.7).
- `/fix` has been removed; if an old version left a `fix` skill behind, `install-global-skills.sh` deletes it.
- Only the revision tickets (`.agents/issues/`) stay protected: approving/rejecting must be done by you.

The CLI's interactive commands (`/remote-control`, `/leafgit-remote`, `/compact`, `/model`, `/cost`, `/status`, `/clear`, `/memory`, `/review`, `/mcp`, `/help`, `/plan`, `/approvals`, `/diff`) only run in the **CLI Terminal** (an agent already open in a terminal), not in the chat pane, because the chat calls the agent without a terminal. Typing them in the chat gets a message pointing to the CLI Terminal; picking them from the `/` menu does too. Skills and custom commands (for example `/critical-peer-reviewer`) still work in the chat.

### 3.10c. Agent memory (`.agents/`): `lgit memory` and the Memory tab

`lgit memory [name] [--json] [-p <project>]` lists the memory files (for example `DECISIONS`), the timeline of dated entries, the paper's skills and the number of tickets. The **Memory** tab in the Web UI shows the same content with count charts; click a file or skill to open it in the IDE. Press **Refresh** after an agent writes more.

### 3.10d. Automated testing (matrix and agent evals)

- `python tests/qa/run_matrix.py --out matrix-report --doc qa/TEST_MATRIX.md` runs the CLI, HTTP/MCP and Playwright in a sandbox (fake accounts, no network). The job fails if a command, route, MCP tool or page handler has no case. Result: [TEST_MATRIX.md](../qa/TEST_MATRIX.md).
- `tests/evals/` uses UiPath `coder_eval` (pinned) to grade a real agent on a sample paper; `coder_eval plan` costs no tokens, `run` needs `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` (created with `claude setup-token` on a Pro/Max plan). CI only runs `plan` unless triggered by hand.

### 3.11. Select text and ask the AI to fix it

1. **IDE** tab: select a piece of LaTeX (or text on the PDF) and press **✨ AI Edit Selection**.
2. A small chat box appears next to the selection. Type your request or pick a preset.
3. The AI returns a word-by-word diff. **Approve** writes it to the file and recompiles; **Reject** or ✕ leaves the file as it was.
4. If you are not satisfied, type more ("shorter") to get a new proposal, or ask a question without changing anything.

Only the selected lines can change. Claude runs with no tools and no MCP; Codex runs with a read-only sandbox, Agy with `--sandbox`. The **Auto** checkbox applies at once, without asking.

## 4. Two ways (2 options) to use AI agents with LeafGit

LeafGit supports **2 ways of working** side by side, depending on your habits — both use the same set of **61 official MCP tools**, the `/leafgit-remote` MCP Prompt, the same `.paper_materials/` store and real-time session history sync over WebSocket:

| Criterion | Option 1: Connect MCP directly through an AI CLI (`ai-agents` / host) | Option 2: Use the MCP chatbox in the Web UI (Tab 5) |
|---|---|---|
| **How you interact** | Chat directly in a `claude` CLI, `agy` CLI or `codex` CLI session; run `lgit ps --json` (or `list_projects`) to pick a project, then pass `-p <name>`; type **`/leafgit-remote`** to sync in real time to Tab 5. | Chat visually in the Claude Web / Antigravity style conversation pane of LeafGit's Tab 5. |
| **Model selection** | By the CLI's configuration (`--model ...`). | Pick instantly from the **Live Model Pool** (updated in real time from **Claude · Antigravity · Codex** with the `↻ Sync Live` button). |
| **Attaching images / files** | Drag and drop, or type `@path` in the CLI. | **Paste screenshots (`Ctrl+V`)**, drag PDF/CSV/LaTeX or press `+ Attach` / `🖼 Image` -> saved to `.paper_materials/chat_attachments/` and forwarded as `@path`. |
| **Remote Web Session** | Type `/remote-control` + `/leafgit-remote <url>` in the CLI -> each turn is streamed to LeafGit's Tab 5 through Hook/MCP. | Press `✦ Claude` / `◈ Agy` / `⬡ Codex` or the **`⚡ Setup /leafgit-remote & Hooks`** button -> captures the URL and adds the **Open in Claude/Antigravity/Codex Web ↗** button. |

### Option 1 — Direct MCP connection & `/leafgit-remote` real-time sync

Run `lgit mcp-config` to print the configuration:

```bash
# 1. Connect an AI CLI to LeafGit MCP (stdio, no server needed)
claude mcp add leafgit -- lgit mcp
# Antigravity (agy): add to mcp_config.json
#   {"mcpServers": {"leafgit": {"command": "lgit", "args": ["mcp"]}}}

# 2. List registered projects to pick the right `-p <name>`
lgit ps --json

# 3. (Optional, once per repo) Install the /leafgit-remote slash command & Claude Code hooks
lgit remote init-hooks
```

In a live `claude` / `agy` / `codex` session:
1. Type `/remote-control` (if you want to use Claude Web / Antigravity Web alongside).
2. Type `/leafgit-remote <remote_control_url>` (or `/mcp__leafgit__leafgit-remote` through the MCP Prompt).
3. Every conversation turn (`UserPromptSubmit`, `Stop`, `PreCompact`) and the `/remote-control` link are streamed in real time through `POST /api/remote-sync/event` -> WebSocket `/ws/events` to **Tab 5 of the LeafGit Web UI**, without reloading the page.

### Option 2 — Use the MCP chatbox in the LeafGit Web UI directly (Tab 5)

1. Open **Tab `5. AI Sessions`** -> press **`+ New Chat Session`**.
2. Open the **Live Model Pool** on the title bar (press **`↻ Sync Live`** to fetch the newest model list from the providers) and choose a suitable model from **Claude**, **Antigravity** or **Codex**.
3. Choose the mandatory `Skill` (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`), paste images (`Ctrl+V`) or drag in experiment documents, then press **Enter**. The server runs your CLI in non-interactive mode (`claude -p`, `agy -p`, `codex exec`) in the paper folder and puts the answer in the chat pane. Tool permissions follow that CLI's own configuration; in this mode the CLI cannot ask you back. Commands starting with `/` are sent to the open terminal (if there is one).
4. To switch to the provider's own web interface, press **`🔗 Remote`** (or type `/remote` in the PTY Drawer) and press **Detach** so the session stays alive in the background.

> [!TIP]
> The [AGENT.md](../AGENT.md) file in the root folder already sets out the mandatory procedure for both options: run `lgit ps --json` / `list_projects` to pick the right project, read `skills/` before writing, draw every figure as standalone TikZ into `images/` with `create_and_compile_tikz_figure`, produce the 4-column table with `apply_reviewer_revision` before fixing review comments, run `check_repo_layout()` before syncing, and call `log_agent_session` after each working session.

---

## 5. Moving from the old container version

1. Back up, and move the paper repos out into ordinary folders (with a named volume: `podman volume export leafgit-papers -o papers.tar`, then extract).
2. On the **host**: for the 1.5–1.7 RPM, `leafgit down` then `sudo dnf remove leafgit`; for a container started by hand, `podman rm -f leafgit` (it holds port 8765). Keep the volume until you are sure. The **Update** button of 1.7.0 cannot reach this version: it fails at the image download step and installs nothing.
3. In the **toolbox**: if you created symlinks following the old instructions, `sudo rm -f /usr/local/bin/lgit /usr/local/bin/leafgit` (they come before `/usr/bin`; the RPM itself removes the links that point into `/run/host`).
4. Install the new version in the toolbox, `lgit register` each repo again and sign in again.

---

## 6. Troubleshooting

- **The Web UI (`http://127.0.0.1:8765`) does not respond:** `lgit info`, `lgit logs`, then `lgit up`. If the port is busy, `lgit up --port <other>`.
- **Overleaf breaks close to a deadline:** you can still compile and commit as usual; `lgit sync` still pushes to GitHub before reporting the error. Run `lgit export-zip` (or **Sync → Download zip**), then on Overleaf choose **New Project → Upload Project**.
- **NotebookLM is broken:** `lgit nlm ask` and the `notebooklm_query` tool switch to reading the `.bib` file and `materials/REFERENCES.md` (or `.paper_materials/REFERENCES.md`) in the repo, and say why.
- **`lgit register` refuses:** the folder must be inside a Git repo; project names may only contain letters, digits, `.`, `_`, `-`.
- **`lgit ps` reports `missing` or `no git`:** the folder was deleted/moved, or is no longer a Git repo. `lgit project remove <name>`, then register again.
- **The "Sign in with Firefox" button is disabled:** the server has no graphical session. Run `lgit down && lgit up` from a terminal on the desktop. You can still sign in to GitHub with `lgit auth github`.
- **Open Project reports that `zenity` is missing:** `sudo dnf reinstall leafgit`, or `lgit register` in a terminal.
- **A file does not reach Overleaf, or there is a warning on `lgit push` / `lgit sync`:**
  Check whether the file is in `others/`, `.paper_materials/` or `skills/`, is blocked by `.gitignore`, is a `.pdf` that is not `\includegraphics`'d, or is a text file over Overleaf's **2 MB** limit. Run `lgit repo check` to find this before syncing.
