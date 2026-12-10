# Plan vNext: `lgit new` and Revision Tickets

Status: **all 5 parts are written**, released in 1.11.0 after 1.10.0. Built in parallel at the author's request on 2026-12-09.

## Agreed with the author (2026-12-09)

- Folders follow the current standard: `.paper_materials/` (instead of `materials/`), `images/exp/` (instead of `image/exp/`), `others/raw_outputs/`, `sections/`.
- Keep things off Overleaf with the hard-coded list in `overleaf_wrapper.py` (`.agents` was added in 1.10.0). No `.olignore`.
- The process stays the same: each part is a separate merge into `dev`, tests reach 100% coverage; `dev` → `main` through a PR reviewed by the agent on the main branch.

## Changes from the proposal, to match the current code

- The API uses `/api/...`, with no `v1`.
- Projects are registered the way `lgit register` does it (there is no `lgit open` yet).
- `--from-overleaf <ID>` only accepts a project already in the account (open a Gallery template first). LeafGit does not create Overleaf projects; linking is still run by the author in a terminal.
- `latexdiff` must be added to the dependencies in `nfpm.yaml`.
- `issue approve`/`reject` must run in a terminal, and have no MCP tool. An agent with a terminal can still edit the ticket files, so this is a process guard, not a security boundary.

## `lgit new`

`lgit new <name> (--from-overleaf <ID> | --template <name>) [--with-memory|--no-memory]`, memory on by default; the Web UI has a `+ New Project` button.

1. Create the folder, `git init`, make the first commit on `main`, switch to `dev`.
2. Template: `~/.config/leafgit/templates/<name>/` first, otherwise the built-in one (data files, not hard-coded); or pull from Overleaf.
3. Layout: `.paper_materials/` (read-only input of paper-orchestra), `others/raw_outputs/`, `images/exp/` (finished images only), `sections/`.
4. With memory: `AGENTS.md`; `.agents/skills/proj-domain/SKILL.md`; `.agents/skills/proj-memory-evolve/SKILL.md` (proposals only, the agent does not edit `SKILL.md` itself); `.agents/memory/{HANDOFF,DECISIONS,PITFALLS,PROPOSALS}.md`; `.agents/issues/`.
5. Register and open the project. On a failure midway, clean up the folder just created; never overwrite an existing folder.

## Revision Ticket: `.agents/issues/REV-xxx.md`

```yaml
---
id: REV-001
source: "Reviewer #2 - Comment 4"
type: minor-wording          # minor-wording | major-method | new-exp | figure
status: open                 # open | blocked | in_progress | needs_review | resolved
target: "sections/03_method.tex#L45-L62"
conflicts_with: ["REV-005"]
depends_on: []
commit: ""
---

## Original request
<The reviewer's comment verbatim, or the author's note>

## Revision guidance (set by the author)
<The chosen resolution, required when there is a conflict>

## Reviewer response (drafted by the agent after the fix)
> We thank the reviewer for this insightful comment...
```

- `open`/`blocked` → `in_progress` → `needs_review` → `resolved`.
- An agent can only submit up to `needs_review`, with a valid `commit` and a draft response. Only the user can `approve` or `reject --note` (back to `open`).
- A `conflicts_with` not settled in *Revision guidance* raises a warning and stops the agent from editing `.tex`.
- CLI: `lgit issue list [--status] [--source]`, `new --source --type --target`, `show`, `approve`, `reject --note`, `export-rebuttal [--with-latexdiff <commit>]` (produces `response_to_reviewers.tex`).
- MCP: `leafgit_issue_list`, `leafgit_issue_get`, `leafgit_issue_create`, `leafgit_issue_submit_fix`.
- Web: Issues panel (filter by `status`/`source`, red warning on conflicts, create a ticket from a selection, word diff of the `commit` next to the PDF, `Approve` / `Request Changes`).

## Order

1. Template loader and skeleton. Tests: with/without memory, user override, no overwrite.
2. CLI `lgit new`, `--from-overleaf`, registration. Tests: faked `overleaf-cli`, rollback on network/cookie errors.
3. `+ New Project` modal and REST API (both local and remote). Tests: API, a new project compiles cleanly.
4. Issue store, state machine, CLI, `export-rebuttal`.
5. MCP tools, REST API, Issues panel.
