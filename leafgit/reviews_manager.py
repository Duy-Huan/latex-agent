"""Multi-round reviewer feedback & Point-by-Point Revision Matrix manager."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from leafgit.fsutil import atomic_write_text
from leafgit.materials import MATERIALS_DIR_NAME

REVIEWS_SUBDIR = "reviews"
VALID_SEVERITIES = {"Major", "Minor"}
GENERATED_REBUTTAL_MD = "rebuttal_response.md"
_REVIEW_ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+]|Comment\s+\d+:|Weakness\s+\d+:)\s+(.+)$")


def _escape_md_cell(value: str) -> str:
    return value.replace("\r\n", " ").replace("\n", " ").replace("\r", " ").replace("|", "\\|")


def _escape_latex_meta(value: str) -> str:
    return (
        value.replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("#", "\\#")
        .replace("&", "\\&")
    )


def _text_to_latex(value: str) -> str:
    """Typeset prose written in Markdown: escape specials and curl quotes, leaving math alone."""
    parts = re.split(r"(\$[^$]*\$)", value)
    for idx in range(0, len(parts), 2):
        prose = re.sub(r"(?<!\\)([%#&_])", r"\\\1", parts[idx])
        parts[idx] = re.sub(r'"([^"]*)"', r"``\1''", prose)
    return "".join(parts)


# Notes to the author, generated while triaging: they are not answers to a reviewer.
_PLAN_EXPERIMENT = "Verify experimental logs in .paper_materials/02_experimental_logs/ first."
_PLAN_EDIT = "Locate exact LaTeX span and apply hard-locked scoped edit."
_NO_RESPONSE = "[Response not written yet]"


class ReviewsManager:
    """Manages .paper_materials/reviews/ (Stanford / IEEE / Scopus reviews & matrices)."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()
        self.reviews_dir = self.repo_path / MATERIALS_DIR_NAME / REVIEWS_SUBDIR

    def _safe_review_path(self, review_file: str) -> Path:
        clean = review_file.strip()
        if (
            not clean
            or clean in {".", ".."}
            or "/" in clean
            or "\\" in clean
            or ".." in clean
            or "\x00" in clean
        ):
            raise ValueError(f"Unsafe review filename: {review_file}")
        target = self.reviews_dir / clean
        if not target.resolve().is_relative_to(self.reviews_dir.resolve()):
            raise ValueError(f"Unsafe review filename: {review_file}")
        return target

    def review_exists(self, review_file: str) -> bool:
        return self._safe_review_path(review_file).is_file()

    def _matrix_path(self, review_file: str) -> Path:
        p = self._safe_review_path(review_file)
        return self.reviews_dir / f"{p.stem}_matrix.json"

    def save_review(self, review_file: str, content: str) -> dict[str, Any]:
        """Store a reviewer feedback file (e.g. round_1_stanford.md, round_2_ieee_tgrs.md)."""
        clean = review_file.strip()
        if clean and not Path(clean).suffix:
            review_file = f"{clean}.md"  # without an extension it would never be listed
        target = self._safe_review_path(review_file)
        atomic_write_text(target, content)
        return {
            "name": target.name,
            "rel_path": target.relative_to(self.repo_path).as_posix(),
            "size": target.stat().st_size,
        }

    def list_reviews(self) -> list[dict[str, Any]]:
        """List all stored review rounds and whether each has a saved Revision Matrix."""
        if not self.reviews_dir.exists():
            return []
        items: list[dict[str, Any]] = []
        reviews_root = self.reviews_dir.resolve()
        for path in sorted(self.reviews_dir.iterdir()):
            # The CLI and the web upload accept plain text reviews as well as Markdown.
            if path.suffix.lower() not in {".md", ".txt"}:
                continue
            if path.name == GENERATED_REBUTTAL_MD or not path.resolve().is_relative_to(
                reviews_root
            ):
                continue
            mpath = self._matrix_path(path.name)
            items.append(
                {
                    "name": path.name,
                    "rel_path": path.relative_to(self.repo_path).as_posix(),
                    "size": path.stat().st_size,
                    "has_matrix": mpath.exists(),
                }
            )
        return items

    def get_matrix(self, review_file: str) -> list[dict[str, str]]:
        """Return saved Point-by-Point Revision Matrix rows for review_file."""
        mpath = self._matrix_path(review_file)
        if not mpath.exists():
            return []
        try:
            data = json.loads(mpath.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            return []
        if not isinstance(data, dict):
            return []
        rows = data.get("rows", [])
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def _format_markdown_table(self, rows: list[dict[str, str]]) -> str:
        lines = [
            "| Ý kiến Reviewer | Mức độ | File/Dòng dự kiến sửa | Nội dung giải trình |",
            "|---|---|---|---|",
        ]
        for r in rows:
            lines.append(
                f"| {_escape_md_cell(str(r.get('reviewer_comment', '')))} "
                f"| {_escape_md_cell(str(r.get('severity', '')))} "
                f"| `{_escape_md_cell(str(r.get('target_location', '')))}` "
                f"| {_escape_md_cell(str(r.get('response_plan', '')))} |"
            )
        return "\n".join(lines)

    def apply_revision(
        self,
        review_file: str,
        revision_matrix: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Enforce 4-column Point-by-Point Revision Matrix before editing .tex files."""
        target = self._safe_review_path(review_file)
        if not target.is_file():
            raise FileNotFoundError(f"Review file not found: {review_file}")
        review_content = target.read_text(encoding="utf-8", errors="replace")

        if not revision_matrix:
            return {
                "status": "matrix_required",
                "review_file": target.name,
                "review_content": review_content,
                "instruction": (
                    "MANDATORY: Before editing any .tex file, generate a 4-column "
                    "Point-by-Point Revision Matrix and call `apply_reviewer_revision` again "
                    "with `revision_matrix`: "
                    "[{'reviewer_comment': ..., 'severity': 'Major'|'Minor', "
                    "'target_location': 'file.tex:L10-L20', 'response_plan': ...}]."
                ),
            }

        validated: list[dict[str, str]] = []
        for idx, row in enumerate(revision_matrix, start=1):
            if not isinstance(row, dict):
                raise ValueError(f"Row {idx} must be a JSON object.")
            sev = str(row.get("severity", "")).strip()
            if sev not in VALID_SEVERITIES:
                raise ValueError(f"Row {idx} invalid severity '{sev}'. Must be 'Major' or 'Minor'.")
            validated.append(
                {
                    "reviewer_comment": str(row.get("reviewer_comment", "")).strip(),
                    "severity": sev,
                    "target_location": str(row.get("target_location", "")).strip(),
                    "response_plan": str(row.get("response_plan", "")).strip(),
                }
            )

        md_table = self._format_markdown_table(validated)
        payload = {
            "review_file": target.name,
            "updated_at": datetime.now(UTC).isoformat(),
            "rows": validated,
            "markdown_table": md_table,
        }
        atomic_write_text(self._matrix_path(target.name), json.dumps(payload, indent=2))
        return {
            "status": "matrix_saved",
            "review_file": target.name,
            "row_count": len(validated),
            "rows": validated,
            "markdown_table": md_table,
        }

    def _classify_comment(self, text: str) -> tuple[str, str]:
        """Heuristic triage into (severity, action_type) for reviewer comments."""
        low = text.lower()
        sev = "Major" if ("[major]" in low or "major" in low or "weakness" in low) else "Minor"
        exp_kw = (
            "ablation",
            "baseline",
            "experiment",
            "dataset",
            "benchmark",
            "runtime",
            "latency",
            "evaluate",
            "empirical",
            "thực nghiệm",
            "kết quả",
        )
        fig_kw = ("figure", "plot", "diagram", "tikz", "table", "chart", "hình", "bảng")
        if any(k in low for k in exp_kw):
            return ("Major", "experiment_needed")
        if any(k in low for k in fig_kw):
            return (sev, "figure_table")
        if low.endswith("?") or "clarify why" in low or "question" in low:
            return (sev, "rebuttal_only")
        return (sev, "text_edit")

    def parse_review_markdown(self, review_file: str) -> dict[str, Any]:
        """Parse a reviewer .md file into structured, triaged ReviewItems with item_ids."""
        target = self._safe_review_path(review_file)
        if not target.is_file():
            raise FileNotFoundError(f"Review file not found: {review_file}")
        raw = target.read_text(encoding="utf-8", errors="replace")
        reviewer_id = target.stem.upper()

        extracted: list[str] = []
        for line in raw.splitlines():
            m = _REVIEW_ITEM_RE.match(line)
            if m and len(m.group(1).strip()) >= 8:
                extracted.append(m.group(1).strip())
        if not extracted and raw.strip():
            extracted = [p.strip() for p in raw.split("\n\n") if len(p.strip()) >= 8]

        rows: list[dict[str, str]] = []
        for idx, comment in enumerate(extracted, start=1):
            sev, action_type = self._classify_comment(comment)
            status = "needs_experiment" if action_type == "experiment_needed" else "pending"
            rows.append(
                {
                    "item_id": f"{reviewer_id}-C{idx}",
                    "reviewer_id": reviewer_id,
                    "reviewer_comment": comment,
                    "severity": sev,
                    "action_type": action_type,
                    "target_location": "TBD",
                    "response_plan": (
                        _PLAN_EXPERIMENT if action_type == "experiment_needed" else _PLAN_EDIT
                    ),
                    "status": status,
                    "linked_edit_id": "",
                    "experiment_spec": (
                        f"Add experimental evidence addressing: {comment}"
                        if action_type == "experiment_needed"
                        else ""
                    ),
                    "experiment_evidence": "",
                    "rebuttal_response": "",
                }
            )

        md_table = self._format_markdown_table(rows)
        payload = {
            "review_file": target.name,
            "updated_at": datetime.now(UTC).isoformat(),
            "rows": rows,
            "markdown_table": md_table,
        }
        atomic_write_text(self._matrix_path(target.name), json.dumps(payload, indent=2))
        return {
            "review_file": target.name,
            "item_count": len(rows),
            "needs_experiment_count": sum(1 for r in rows if r["status"] == "needs_experiment"),
            "rows": rows,
        }

    def update_item(
        self,
        review_file: str,
        item_id: str,
        status: str | None = None,
        target_location: str | None = None,
        response_plan: str | None = None,
        linked_edit_id: str | None = None,
        experiment_spec: str | None = None,
        experiment_evidence: str | None = None,
        rebuttal_response: str | None = None,
    ) -> dict[str, str]:
        """Update status, scoped edit link, experiment evidence, or rebuttal for a review item."""
        mpath = self._matrix_path(review_file)
        if not mpath.is_file():
            raise FileNotFoundError(f"No parsed review matrix found for '{review_file}'.")
        try:
            payload = json.loads(mpath.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"Corrupted review matrix for '{review_file}': {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("rows", []), list):
            raise ValueError(f"Corrupted review matrix for '{review_file}'.")
        rows: list[dict[str, str]] = [r for r in payload.get("rows", []) if isinstance(r, dict)]
        target_row = next((r for r in rows if r.get("item_id") == item_id), None)
        if target_row is None:
            raise KeyError(f"Review item '{item_id}' not found in '{review_file}'.")

        updates = {
            "status": status,
            "target_location": target_location,
            "response_plan": response_plan,
            "linked_edit_id": linked_edit_id,
            "experiment_spec": experiment_spec,
            "experiment_evidence": experiment_evidence,
            "rebuttal_response": rebuttal_response,
        }
        for key, val in updates.items():
            if val is not None:
                target_row[key] = val

        payload["rows"] = rows
        payload["updated_at"] = datetime.now(UTC).isoformat()
        payload["markdown_table"] = self._format_markdown_table(rows)
        atomic_write_text(mpath, json.dumps(payload, indent=2))
        return target_row

    def export_rebuttal_letter(self, review_files: list[str] | None = None) -> dict[str, str]:
        """Export publication-ready Point-by-Point Rebuttal Letter in Markdown and LaTeX."""
        for name in review_files or []:
            if not self.review_exists(name) and not self.get_matrix(name):
                raise FileNotFoundError(f"No such review: {name}")
        self.reviews_dir.mkdir(parents=True, exist_ok=True)
        files = review_files or [item["name"] for item in self.list_reviews() if item["has_matrix"]]
        md_sections = ["# Point-by-Point Response to Reviewers\n"]
        tex_sections = [
            "\\section*{Point-by-Point Response to Reviewers}\n"
            "We sincerely thank all reviewers for their constructive feedback.\n"
        ]
        for fname in files:
            rows = self.get_matrix(fname)
            if not rows:
                continue
            md_sections.append(f"## {fname}\n")
            tex_sections.append(f"\\subsection*{{{_escape_latex_meta(fname.replace('_', ' '))}}}\n")
            for idx, r in enumerate(rows, start=1):
                cid = r.get("item_id") or f"C{idx}"
                comment = r.get("reviewer_comment", "")
                loc = r.get("target_location", "TBD")
                plan = r.get("response_plan", "")
                resp = r.get("rebuttal_response") or (
                    plan if plan not in ("", _PLAN_EXPERIMENT, _PLAN_EDIT) else _NO_RESPONSE
                )
                ev = r.get("experiment_evidence", "")
                sev = r.get("severity", "Minor")
                md_sections.append(
                    f"### {cid} [{sev}]\n"
                    f"> **Reviewer:** {comment}\n\n"
                    f"**Response (`{loc}`):** {resp}\n"
                    + (f"\n*Experimental evidence:* `{ev}`\n" if ev else "")
                )
                tex_sections.append(
                    f"\\paragraph{{{_escape_latex_meta(cid)} ({_escape_latex_meta(sev)})}}\n"
                    f"\\textit{{Reviewer:}} {_text_to_latex(comment)}\\\\\n"
                    f"\\textbf{{Response ({_escape_latex_meta(loc)}):}} {_text_to_latex(resp)}\n"
                )

        md_text = "\n".join(md_sections).strip() + "\n"
        tex_text = "\n".join(tex_sections).strip() + "\n"
        md_path = self.reviews_dir / GENERATED_REBUTTAL_MD
        tex_path = self.reviews_dir / "rebuttal_response.tex"
        atomic_write_text(md_path, md_text)
        atomic_write_text(tex_path, tex_text)
        return {
            "markdown_path": md_path.relative_to(self.repo_path).as_posix(),
            "latex_path": tex_path.relative_to(self.repo_path).as_posix(),
            "markdown": md_text,
            "latex": tex_text,
        }
