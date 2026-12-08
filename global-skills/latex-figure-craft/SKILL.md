---
name: latex-figure-craft
description: "Run when creating or editing any figure, TikZ diagram, plot or table in a LaTeX manuscript. Enforces journal-quality float placement, caption position, booktabs tables, best and second-best marking, vector output and readable fonts."
---

# LaTeX figure and table craft

## Where files go

Follow what the repository already uses. Never create a second convention.

| Repository | Figure output | TikZ source |
|---|---|---|
| LeafGit layout (has `images/`) | `images/<name>.pdf` | `images/<name>.tex` (use `create_and_compile_tikz_figure`) |
| Has `image/` and `tikz_src/`, or has neither | `image/<name>.pdf` | `tikz_src/<name>.tex` |

Diagrams and charts are vector `.pdf`. `.png` only for experimental images, at 300 DPI or more at printed size.

## Floats

- Place at the top of the page: `[t]` or `[tb]`. In two-column layouts `figure*` and `table*` use `[t]`.
- No `[H]` or `[h!]`: they leave large gaps.
- Table: `\caption` ABOVE. Figure: `\caption` BELOW. `\label` right after `\caption`.

## Tables

- `booktabs`: `\toprule`, `\midrule`, `\bottomrule`. No vertical rules (`|c|c|`), no `\hline`. `\cmidrule` is fine for grouped headers.
- Do not shrink with `\resizebox{\linewidth}{!}{...}`. If too wide: shorten headers, reduce `\tabcolsep`, use `table*`, or split.
- Mark the best value with `\textbf{}` and the second best with `\underline{}`, per metric and per comparison group. Show the direction in the header (`$\uparrow$` or `$\downarrow$`). Rank from the numbers each time; ties share the mark.

## TikZ and plots

- Muted, harmonious colours, readable in greyscale and by colour-blind readers.
- Relative placement with the `positioning` library; avoid hand-picked absolute coordinates.
- Design at the printed width (column or text width) so that no scaling is needed. Text in the figure is at least `\footnotesize` (8 to 9~pt) after inclusion.
- Same font family and math font as the paper.
- Do not paste large TikZ code into the main text; compile it separately.

## Check before you finish

Compile, then look at the page itself (for example `pdftoppm -r 110 -png main.pdf /tmp/page` and read the images): no overlapping labels or arrows through text, nothing cut off, legible fonts, each float near its first reference.
