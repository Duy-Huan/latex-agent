---
name: academic-prose-guard
description: "Run when writing or editing prose in a LaTeX manuscript (abstract, introduction, related work, analysis, conclusion, polishing, proofreading). Removes AI boilerplate and unsupported superlatives and enforces abbreviation, abstract and micro-typography rules."
---

# Academic prose guard

Edit meaning-preserving. Never change a number, citation key, label or equation while polishing.

## Claims need evidence

- An intensity word (significant, substantial, superior, remarkable, dramatic, outstanding, considerable, and their adverbs) needs a concrete number in the same sentence or the next one.
- No number: rewrite as a neutral description of the mechanism.
- Use "statistically significant" only with a reported test.

Bad: `Our method significantly improves quality.`
Good: `Our method raises PSNR by 1.3~dB over the best baseline (Table~\ref{tab:main}).`
Good without data: `The skip connection carries high-frequency detail to the decoder.`

## No boilerplate

Never use: delve into, tapestry, testament to, realm of, groundbreaking, ever-evolving. Also cut filler such as "it is worth noting that", "in today's world", "plays a crucial role", "pave the way".

## Abbreviations and abstract

- At the first use in the body write `Full Term (ABBR)`, then only `ABBR`. The abstract is separate: define there too if used there.
- No `\cite{}` in the abstract unless the venue template asks for it.

## Rhythm and typography

- Prefer short, active sentences.
- The same sentence opening pattern (for example "By doing X, ...") at most twice in a paragraph.
- Non-breaking space before references, citations and units: `Fig.~\ref{fig:a}`, `Table~\ref{tab:b}`, `method~\cite{key}`, `42.5~dB`, `10~ms`. If the project loads `siunitx`, use `\SI`/`\qty` instead.
- LaTeX quotes only: ``like this''. Never straight quotes `"..."` in text.

## Check before you finish

Run from the paper's root and fix or justify every hit (code listings and `\verb` are exceptions):

```bash
grep -rniE 'delve|tapestry|testament to|realm of|groundbreaking|ever-evolving' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
grep -rniE 'significant|substantial|superior|remarkabl|dramatic|outstanding' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
grep -rnE '(Fig\.|Figure|Table|Section|Eq\.) +\\(eq)?ref|[A-Za-z] +\\cite' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
grep -rnE '(^|[^\\])"[A-Za-z]' --exclude-dir=.paper_materials --exclude-dir=others --include='*.tex' .
```
