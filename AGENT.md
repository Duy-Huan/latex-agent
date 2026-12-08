# LeafGit AI Agent Operating Guide (`claude` CLI & `agy` CLI)

This repository is managed by **LeafGit (`lgit`)** with Dual-Mode MCP (`stdio` + `SSE/HTTP`) and the **PaperOrchestra** 5-stage scientific writing pipeline.

## 1. Connect via MCP SSE/HTTP

Configure your AI CLI to connect to the running LeafGit container (`:8765`):

- **Claude Code (`claude` CLI):**
  ```bash
  claude mcp add --transport sse leafgit "http://localhost:8765/mcp/sse?agent=claude"
  ```
- **Antigravity (`agy` CLI):**
  `agy` speaks Streamable HTTP, not SSE:
  ```bash
  agy mcp add leafgit "http://localhost:8765/mcp/http?agent=agy"
  ```

## 2. Mandatory Skills, PaperOrchestra & TikZ Rules

1. **Load Paper Skills FIRST (Mandatory):** Before writing or editing any section, call `list_paper_skills()` and `get_paper_skill(<skill_name>)` (e.g. `ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`) from `<repo>/skills/`.
2. **Inspect Materials:** Call `orchestra_status()` and `orchestra_get_materials()` to read `.paper_materials/`.
3. **TikZ Figures (`images/` folder — Synced to Overleaf):**
   - ALL figures (papers & theses) MUST live in `images/`.
   - Always use `create_and_compile_tikz_figure(figure_name, tikz_code, layout, caption)` to create standalone `images/<name>.tex`, compile to `images/<name>.pdf`, and import into `main.tex`.
4. **Literature Grounding:** Run `enrich_bib_metadata()`, `read_cited_paper(cite_key)`, and `verify_citations()` before drafting *Introduction* & *Related Work*.
5. **Reviewer Revisions (`.paper_materials/reviews/`):**
   - Before editing `.tex` for any reviewer feedback (Stanford Agentic Reviewer, IEEE/Scopus), you **MUST** call `apply_reviewer_revision(paper_name, review_file, revision_matrix=[...])` with the 4-column Point-by-Point Revision Matrix (`reviewer_comment`, `severity`, `target_location`, `response_plan`).
6. **Commit, Sync & Session Log:** Run `compile_project()`, `git_commit_and_push()`, `sync_3way()`, and **always** call `log_agent_session(...)` at the end of every task.

## 3. Mandatory Session Logging

After completing **every** writing, editing, or review task, you **MUST** call:

```text
log_agent_session(
  agent_name="claude",          # or "agy"
  session_title="Short title",
  user_intent="What the user asked for",
  agent_response_summary="Concise summary of edits, compile status, and commit SHA"
)
```

This records the session in LeafGit's SQLite audit log and appends a git-friendly summary to `.paper_materials/agent_sessions/sessions.jsonl` (excluded from Overleaf sync).
