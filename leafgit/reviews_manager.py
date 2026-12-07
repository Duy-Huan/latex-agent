"""Multi-round reviewer feedback & Point-by-Point Revision Matrix manager."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from leafgit.materials import MATERIALS_DIR_NAME

REVIEWS_SUBDIR = "reviews"
VALID_SEVERITIES = {"Major", "Minor"}


class ReviewsManager:
    """Manages .paper_materials/reviews/ (Stanford / IEEE / Scopus reviews & matrices)."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()
        self.reviews_dir = self.repo_path / MATERIALS_DIR_NAME / REVIEWS_SUBDIR

    def _safe_review_path(self, review_file: str) -> Path:
        clean = review_file.strip()
        if not clean or "/" in clean or "\\" in clean or ".." in clean:
            raise ValueError(f"Unsafe review filename: {review_file}")
        return self.reviews_dir / clean

    def _matrix_path(self, review_file: str) -> Path:
        p = self._safe_review_path(review_file)
        return self.reviews_dir / f"{p.stem}_matrix.json"

    def save_review(self, review_file: str, content: str) -> dict[str, Any]:
        """Store a reviewer feedback file (e.g. round_1_stanford.md, round_2_ieee_tgrs.md)."""
        target = self._safe_review_path(review_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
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
        for path in sorted(self.reviews_dir.glob("*.md")):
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
        data = json.loads(mpath.read_text(encoding="utf-8"))
        return list(data.get("rows", []))

    def _format_markdown_table(self, rows: list[dict[str, str]]) -> str:
        lines = [
            "| Ý kiến Reviewer | Mức độ | File/Dòng dự kiến sửa | Nội dung giải trình |",
            "|---|---|---|---|",
        ]
        for r in rows:
            lines.append(
                f"| {r['reviewer_comment']} | {r['severity']} | "
                f"`{r['target_location']}` | {r['response_plan']} |"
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
        self._matrix_path(target.name).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {
            "status": "matrix_saved",
            "review_file": target.name,
            "row_count": len(validated),
            "rows": validated,
            "markdown_table": md_table,
        }
