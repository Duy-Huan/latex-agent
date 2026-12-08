---
name: paper-workflow-orchestrator
description: "Run before writing or restructuring a LaTeX paper or thesis (draft a paper, write a section, continue the manuscript, viết bài báo). Loads project context and enforces a gated 5-step order so sections do not drift apart. Calls the other paper skills at the right step."
---

# Paper workflow orchestrator

Never write a whole paper in one pass. Work one step at a time and finish its exit check before starting the next.

## 0. Load project context (before any writing)

1. Find the local project skills named `proj-*`: `skills/proj-*.md`, `skills/proj-*/SKILL.md`, `.claude/skills/proj-*/SKILL.md`, `.agents/skills/proj-*/SKILL.md`. Read all of them. Their rules override this file where they conflict.
2. Read every `.md` file under `materials/` and `.paper_materials/` (skip `.paper_materials/agent_sessions/`). Note which data files exist beside them.
3. With the LeafGit MCP server: pick the project (`list_projects`, then pass `project=` on every call), then `orchestra_get_materials`, `list_paper_skills`, `get_paper_skill`.
4. Write down, in your reply: the claimed contributions, the target venue and template, page limit, double-blind or not, and what data is missing.

If there is no description of the contributions, or a result the paper needs has no data, stop and ask the author. Do not invent either.

## Resuming

If the manuscript already exists, find the first step whose exit check fails and resume there. A request for one small edit does not need the whole pipeline, but `fact-and-citation-lock` and `academic-prose-guard` still apply.

## The five steps (in order, no skipping)

| Step | Do | Exit check |
|---|---|---|
| 1. Outline | Fix the argument: problem, gap, contributions, evidence for each. Map sections to them. Save it (`orchestra_save_outline`). Show it to the author before drafting. | Every contribution has a section and a piece of evidence; the author has seen the outline. |
| 2. Method and figures | Write the method. Draw diagrams following `latex-figure-craft`. | Every symbol defined (`fact-and-citation-lock`); figures compile. |
| 3. Experiments and tables | Turn data from the materials into booktabs tables; analyse the results, including where the method loses. | Every number traceable to a source file. |
| 4. Framing | Introduction, Related Work, then Conclusion and Abstract last. Claim only what step 3 shows. Edit with `academic-prose-guard`. | Each claim in Abstract and Introduction points to a table, figure or equation. |
| 5. Verify and package | Compile (`compile_project`), run `critical-peer-reviewer`, then `git-overleaf-release-guard`. | Reviewer verdict PASS and release guard clean. |

If step 3 contradicts the argument from step 1, go back to step 1. Do not bend the text around the data.

At the end of each step: compile, commit, and report what was done and what is still open.

## Parallel work on Orca

- Only split work that does not share a file: one worker per section file (`sections/<name>.tex`, `chapters/<name>.tex`) or per figure. Each worker gets its own Git worktree (`orca_dispatch_fleet`, or Orca `new-child` worktrees).
- `main.tex`, `refs.bib` and the notation table have one owner: you. Workers propose changes in their report.
- Before dispatching, run `git_worktrees_status`. Give each worker the contributions, notation, data files and the skills to follow.
- Steps stay sequential: parallelise inside a step, never across steps.
- Merge one worktree at a time (`orca_sync_and_merge`), compile after each merge, and read the diff before accepting it.
