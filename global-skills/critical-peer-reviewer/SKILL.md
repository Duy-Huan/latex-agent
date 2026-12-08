---
name: critical-peer-reviewer
description: "Run before calling a manuscript finished, before submission or sync, or when asked to review a paper. Acts as an adversarial Q1 journal reviewer, checks the compile log and PDF layout, blocks template hacking, and loops until all CRITICAL issues are fixed."
---

# Critical peer reviewer

Review as someone who did not write the paper and wants to reject it. If another agent or a fresh session is available, let it review.

## 1. Content

Read the whole manuscript, then check it against `materials/` and `.paper_materials/`:

- Does each contribution have evidence? Do Abstract and Conclusion claim more than the results show?
- Unstated or weak assumptions, missing or unfair baselines, missing ablations, variance or significance.
- Results where the method loses that are not explained.
- Numbers and citations that do not match their source (`fact-and-citation-lock`).

## 2. Build and PDF

- `compile_project` (or `latexmk`). Required: 0 errors, 0 undefined references or citations, no `??` in the PDF text (`pdftotext main.pdf - | grep -n '??'`).
- Overfull boxes: in the `warnings` of `compile_project`, or `grep -n 'Overfull' main.log`. Fix those in equations and tables and any that visibly cross the margin or column.
- Look at every page: overlapping text in figures, floats far from their reference, large blank areas.

## 3. Template integrity (desk-reject gate)

Scan the manuscript's own sources (not the venue's `.cls`/`.sty`/`.bst`):

```bash
grep -rnE '\\vspace\*?\{ *-|\\vskip *-|\\baselinestretch|\\linespread|\\usepackage(\[[^]]*\])?\{(geometry|fullpage|savetrees)\}|\\geometry|\\(setlength|addtolength)\{?\\(textwidth|textheight|topmargin|oddsidemargin|evensidemargin|columnsep|parskip)|\\fontsize' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
```

CRITICAL: changing margins, text size, line spacing or column separation; negative `\vspace` larger than half a line, or used repeatedly to fit the page limit. Anything the venue's own template contains is allowed.

Also required: Abstract, Index Terms or Keywords (as the template names them), References, page limit, and the anonymity rules of the venue.

## 4. Fix loop

Report each issue as `CRITICAL` or `MINOR` with file, line and the fix.

- CRITICAL: wrong or unsupported number or claim, invented citation, compile error, undefined reference, content past the margin, template hack, missing required part, broken anonymity.
- MINOR: wording, typography, cosmetic layout.

Fix every CRITICAL, recompile, and review again. If a CRITICAL cannot be fixed (for example it needs a new experiment), the verdict is FAIL: say so. Do not report the paper as finished.

## 5. Record the verdict

Commit the sources, then write `.paper_materials/release_gate.md`:

```markdown
verdict: PASS or FAIL
commit: <output of git rev-parse HEAD>
open_critical: <number>
open_minor: <number>
```

followed by the issue list. `git-overleaf-release-guard` reads this file.
