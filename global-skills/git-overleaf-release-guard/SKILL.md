---
name: git-overleaf-release-guard
description: "Run before pushing or syncing a paper to GitHub or Overleaf, and before submitting it. Cleans LaTeX build files safely, checks size limits, runs the double-blind anonymity scan, and refuses to push with merge conflicts or without a passed peer review."
---

# Git and Overleaf release guard

Run all checks, report each as PASS or FAIL, and do not push or sync if any fails.

## 1. Clean build files (untracked ones only)

Only a file that sits next to the `.tex` of the same name is a build file (`main.log` beside `main.tex`). Any other `.log` or `.out` may be an experiment result: never delete it. Tracked files (for example a `.bbl` a venue asks for) stay.

First list, and read the list:

```bash
git ls-files --others -z -- '*.aux' '*.log' '*.out' '*.bbl' '*.fls' '*.fdb_latexmk' | while IFS= read -r -d '' f; do case "$f" in others/*|materials/*|.paper_materials/*) continue ;; esac; if [ -f "${f%.*}.tex" ]; then printf '%s\n' "$f"; fi; done
```

Then, only if every listed file is a LaTeX by-product, delete those:

```bash
git ls-files --others -z -- '*.aux' '*.log' '*.out' '*.bbl' '*.fls' '*.fdb_latexmk' | while IFS= read -r -d '' f; do case "$f" in others/*|materials/*|.paper_materials/*) continue ;; esac; if [ -f "${f%.*}.tex" ]; then rm -f -- "$f"; fi; done
```

## 2. Overleaf Free limits

- With LeafGit run `check_repo_layout` (`lgit repo check`) and fix every error. A text file over 2 MB cannot be synced.
- Check `du -sh images image 2>/dev/null`. Warn above 50 MB in total or 10 MB for one file; compress or resize before syncing.

## 3. Anonymity (only when preparing a double-blind version)

Active when the author says so or the venue guideline says double-blind. Search every `.tex` (comments included), `.bib`, and the figures' text and metadata:

- author names, e-mail addresses, affiliations, lab and grant names (take them from the title block, `git log --format='%an %ae' | sort -u`, and ask the author);
- Acknowledgments and funding sections;
- personal or lab links, especially `github.com/<user>`, and phrases such as "our previous work [x]";
- `% ...` comments (they are visible in the submitted sources);
- PDF metadata: `pdfinfo main.pdf`, and for each included figure.

```bash
grep -rniE 'acknowledg|github\.com|gitlab\.com|@[a-z0-9.-]+\.[a-z]{2,}|university|institute' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' --include='*.bib' .
```

Overleaf project history and a public GitHub repository can also reveal identity: tell the author.

## 4. Git safety

```bash
git grep -nE '^(<<<<<<<|>>>>>>>)( |$)' -- . ; git ls-files -u
```

Any output means unresolved conflicts: stop.

Read `.paper_materials/release_gate.md`. It must say `verdict: PASS`, and the paper must not have changed since:

```bash
git diff --stat <commit-from-the-file> -- '*.tex' '*.bib' '*.cls' '*.sty' images image tikz_src
```

Output, a missing file or FAIL: run `critical-peer-reviewer` again first. If the author explicitly wants to sync a draft anyway (for example to share work in progress), say what is unverified and let them decide. This never applies to a submission.

## 5. Sync

Preview first (`sync_3way` with `dry_run=true`), then sync. Show the author everything the sync reports as not done. Never use `force` without being asked.
