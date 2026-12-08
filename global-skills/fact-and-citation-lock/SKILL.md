---
name: fact-and-citation-lock
description: "Run whenever a LaTeX manuscript contains numbers, results tables, citations, cross-references or equations. Locks every number to the project's data files, forbids invented citations and hard-coded numbering, and enforces math typesetting."
---

# Fact and citation lock

## One source of truth

- Every number in text and tables must match a file under `materials/` or `.paper_materials/` (experimental logs). Read the file; do not rely on memory or an earlier draft.
- Never interpolate, estimate, extrapolate or fill a gap with a plausible value. Round only from the source value, consistently, never adding digits.
- A difference or ratio may be computed from source values; record it in a comment: `% derived: 32.41 - 31.10, materials/results.csv`.
- Next to each table note the source: `% source: .paper_materials/02_experimental_logs/<file>`.
- Missing data: write `\textbf{[TODO: missing data]}`, tell the author, and do not mark the step done.
- Two sources disagree: stop and ask.

## Citations and references

- `\cite{key}` only for keys that exist in the project's `.bib` files (`list_references`, `verify_citations`). Never write a BibTeX entry from memory.
- Before saying what a paper claims, read it (`read_cited_paper`, `notebooklm_query`) or leave the claim out.
- Never type numbers by hand ("Fig. 2", "Table 1", "Eq. (4)", "Section 3"). Use `\ref{}` and `\eqref{}` with labels.

## Math

- Use the symbols and dimensions declared in the project's notation document. A new variable is explained right below its equation and added to that document.
- Text subscripts go in `\text{}`: `L_{\text{total}}`, not `L_{total}`. Use `\max`, `\min`, `\log`, `\exp`, `\arg\max`.
- An equation is part of a sentence: end it with `,` or `.`.
- No blank line between `\end{equation}` and `where ...` (it would indent a new paragraph).
- In two-column layouts break long equations with `split`, `multline` or `align` instead of letting them overflow.

## Check before you finish

```bash
grep -rnE '(Fig\.|Figure|Table|Eq\.|Section)[~ ]\(?[0-9]' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
grep -rnE '_\{[A-Za-z]{3,}\}' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
grep -rn 'TODO: missing data' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
```

Then go through every number of each table you touched against its source file and report how many you checked and any mismatch.
