# 🍃 LeafGit (`lgit`)

**Local-first LaTeX authoring, GitHub version control, and Overleaf Free sync platform** — packaged inside a rootless **Podman Container** with:

1. **CLI (`lgit`)**: Manage multiple local GitHub LaTeX paper repos, auto-backup Git commits before Overleaf pulls, compile locally with TeX Live, and sync bidirectionally with Overleaf Free (powered by [`dylantmoore/overleaf-cli`](https://github.com/dylantmoore/overleaf-cli)).
2. **MCP Server (`FastMCP` over `stdio`)**: Lets AI Agents (Claude Code, Antigravity) read/write `.tex`/`.bib` files, compile locally and inspect structured TeX diagnostics, commit/push to GitHub, and pull/push Overleaf.
3. **Web IDE & Sync Dashboard (`FastAPI` + `WebSocket`)**:
   - **Tab 1 — LaTeX IDE & PDF**: Overleaf-style split pane (file tree + CodeMirror 6 editor + live PDF preview + `Ctrl+S` save & compile + Find/Grep/Replace + error diagnostics).
   - **Tab 2 — Git & Sync Monitor**: 3-Way Git <-> Overleaf sync, worktree parity, GitTree graph, commit/push form, and real-time WebSocket event feed.
   - **Tab 3 — MCP Server Playground**: 30 official Dual-Mode MCP tools (`stdio` + `/mcp/sse`).
   - **Tab 4 — Visual Reference Manager**: Google Scholar BibTeX sync/normalizer, Semantic Scholar / Crossref enrichment, `pypdf` paper reader & citation verifier.
   - **Tab 5 — AI Sessions & Live Model Pool**: Claude Web / Antigravity-style multimodal chat (paste images, drag-drop files, live Model Pool for Claude / Antigravity / Codex, Remote Web Sessions & interactive PTY terminal).
   - **Tab 6 — PaperOrchestra, Skills & Reviewer Revision Matrix**: 5-stage scientific writing pipeline, `.paper_materials/` & `skills/` Overleaf isolation, standalone TikZ `images/` generator, and 4-column Point-by-Point Revision Matrix.

> **📖 Tài liệu hướng dẫn sử dụng đầy đủ (kèm 9 ảnh chụp màn hình & sổ tay CLI `lgit`):** xem tại **[`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)**.

---

## 1. Build & Run with Rootless Podman

### Build the Container Image

```bash
podman build -t localhost/leafgit:latest -f Containerfile .
```

> **Fedora NVMe storage tip:** The image uses `texlive-scheme-medium` + IEEE/ACM/Elsevier/BibLaTeX/Biber packages (~1.8 GB instead of ~6 GB for `texlive-full`). If your root partition is small, configure Podman `graphroot` on `/mnt/nvme1n1p1/` in `~/.config/containers/storage.conf`.

### Mount Multiple Paper Repositories (`docker-compose.yml`)

Edit `docker-compose.yml` to mount any host folders containing your local GitHub LaTeX repos:

```yaml
volumes:
  - /mnt/nvme1n1p1/papers:/workspace/papers:Z
  - /home/user/thesis-repo:/workspace/thesis:Z
```

Podman does not create missing bind-mount sources, so create them once (`~/.gitconfig` and `~/.ssh` must exist too):

```bash
mkdir -p ~/.config/leafgit ~/.config/overleaf-cli ./papers
```

Start the container in the background (exposes Web UI on port `8765`):

```bash
podman-compose up -d
```

Open `http://localhost:8765` in your browser.

---

## 2. Authenticate Overleaf Free (`overleaf_session2` Cookie)

1. Sign in to [overleaf.com](https://www.overleaf.com) in your browser.
2. Open DevTools → **Application** (Chrome) or **Storage** (Firefox) → **Cookies** → `https://www.overleaf.com`.
3. Copy the value of `overleaf_session2` (starts with `s%3A...`).
4. Save it via CLI (inside container) or in **Tab 2 (Git & Sync Monitor)** of the Web UI:

```bash
podman exec -it leafgit lgit login --cookie "overleaf_session2=s%3A..."
```

---

## 3. CLI (`lgit`) Quick Reference

```bash
# Register multiple local GitHub LaTeX repositories
lgit project add icml2026 /workspace/papers/icml2026 --overleaf-id 65f0a1b2c3d4e5f6a7b8c9d0 --engine pdflatex
lgit project add thesis   /workspace/thesis          --overleaf-id 65f0a1b2c3d4e5f6a7b8c9d1 --engine xelatex

# List & switch active project
lgit project list
lgit project use icml2026

# Check Overleaf session & Git status
lgit status

# Compile locally with TeX Live
lgit compile

# Pull from Overleaf (auto-creates Git safety backup commit first)
lgit pull

# Commit, push to GitHub, and push to Overleaf
lgit push -m "Refine methodology section"

# Bidirectional sync
lgit sync --direction both -m "Sync paper"

# Start Web IDE & Sync Dashboard
lgit ui --host 0.0.0.0 --port 8765

# Start FastMCP stdio server
lgit mcp
```

---

## 4. MCP Integration (Claude Code / Antigravity)

Add `leafgit` to your MCP client configuration (e.g. `.mcp.json` or Claude Code settings) so AI Agents can run tools inside the running Podman container:

```json
{
  "mcpServers": {
    "leafgit": {
      "command": "podman",
      "args": ["exec", "-i", "leafgit", "lgit", "mcp"]
    }
  }
}
```

### Available MCP Tools
- `list_projects` / `switch_project`
- `read_latex_file` / `write_latex_file`
- `compile_project`
- `git_status_and_diff` / `git_commit_and_push`
- `sync_pull_overleaf` / `sync_push_overleaf`

---

## 5. Local Development & Testing (TDD, 100% Coverage)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
ruff format --check .
mypy leafgit
pytest
```