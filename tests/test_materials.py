"""TDD tests for leafgit.materials (.paper_materials/ layout manager)."""

from __future__ import annotations

from pathlib import Path

import pytest

from leafgit.materials import MATERIALS_DIR_NAME, MaterialsManager


def test_materials_manager_init_import_list_read_delete(
    sample_git_repo: Path, tmp_path: Path
) -> None:
    mgr = MaterialsManager(sample_git_repo)
    mgr.ensure_structure()

    base = sample_git_repo / MATERIALS_DIR_NAME
    assert (base / "01_idea_summary.md").exists()
    assert (base / "02_experimental_logs").is_dir()
    assert (base / "03_latex_template").is_dir()
    assert (base / "04_conference_guideline.md").exists()

    # Import text for idea & guideline
    mgr.import_text("idea", "01_idea_summary.md", "# Novel Architecture\nOur method achieves 99%.")
    mgr.import_text(
        "guideline", "04_conference_guideline.md", "Page limit: 8 pages, IEEE double-blind"
    )

    # Import external file into 02_experimental_logs & 03_latex_template
    csv_src = tmp_path / "metrics.csv"
    csv_src.write_text("epoch,acc\n1,0.85\n2,0.95\n", encoding="utf-8")
    cls_src = tmp_path / "IEEEtran.cls"
    cls_src.write_text("% IEEEtran class\n", encoding="utf-8")

    rec_exp = mgr.import_file(csv_src, kind="experiment")
    rec_tpl = mgr.import_file(cls_src, kind="template")
    assert rec_exp.kind == "experiment"
    assert rec_tpl.kind == "template"

    # Import text into experiment folder
    mgr.import_text("experiment", "ablation.json", '{"ours": 95.4}')

    all_items = mgr.list_materials()
    kinds = {m.kind for m in all_items}
    assert kinds == {"idea", "experiment", "template", "guideline"}
    assert len(mgr.list_materials(kind="experiment")) == 2

    # Read material
    content = mgr.read_material("experiment", "metrics.csv")
    assert "0.95" in content
    assert "Novel Architecture" in mgr.read_material("idea", "01_idea_summary.md")

    # Delete material
    assert mgr.delete_material("experiment", "ablation.json") is True
    assert mgr.delete_material("experiment", "missing.json") is False

    # Invalid kind & missing file errors
    with pytest.raises(ValueError, match="Unsupported material kind"):
        mgr.list_materials(kind="invalid")
    with pytest.raises(FileNotFoundError):
        mgr.read_material("experiment", "does_not_exist.csv")
    with pytest.raises(ValueError, match="Unsafe filename"):
        mgr.read_material("experiment", "../../etc/passwd")

    # PDF material extraction via pypdf
    from pypdf import PdfWriter

    pdf_buf = tmp_path / "guide.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with pdf_buf.open("wb") as fp:
        writer.write(fp)
    mgr.import_bytes("experiment", "guide.pdf", pdf_buf.read_bytes())
    assert isinstance(mgr.read_material("experiment", "guide.pdf"), str)
