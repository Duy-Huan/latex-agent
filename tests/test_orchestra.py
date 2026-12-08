"""TDD tests for leafgit.orchestra (Google Research PaperOrchestra 5-stage MCP state machine)."""

from __future__ import annotations

from pathlib import Path

import pytest

from leafgit.materials import MaterialsManager
from leafgit.orchestra import ORCHESTRA_STAGES, PaperOrchestra


def test_orchestra_five_stage_workflow_and_prompts(sample_git_repo: Path) -> None:
    MaterialsManager(sample_git_repo).import_text(
        "idea", "01_idea_summary.md", "Idea: Ultra-fast local LaTeX agent."
    )
    orch = PaperOrchestra(sample_git_repo)

    st = orch.status()
    assert st.current_stage == "materials"
    assert "outline" in ORCHESTRA_STAGES

    # Step 1: Save JSON Outline -> advances to plotting_and_lit
    outline = {
        "title": "LeafGit: Local-First Research Authoring",
        "visualization_plan": [{"fig": "fig1", "type": "architecture"}],
        "research_graph": {"nodes": ["LaTeX", "Overleaf", "MCP"]},
        "writing_plan": ["Abstract", "Introduction", "Method", "Experiments"],
    }
    st1 = orch.save_outline(outline)
    assert st1.current_stage == "plotting_and_lit"
    assert st1.outline_json["title"] == "LeafGit: Local-First Research Authoring"

    # Step 2: Register figure
    st2 = orch.register_figure(
        path="figures/arch.pdf",
        caption="System overview.",
        source_script="scripts/plot_arch.py",
    )
    assert len(st2.figures) == 1
    assert st2.figures[0]["path"] == "figures/arch.pdf"

    # Stage prompts for all 5 stages; plotting prompt directs figures to images/
    for stage in ("outline", "plotting", "literature", "writing", "refinement"):
        prompt = orch.get_stage_prompt(stage)
        assert len(prompt) > 40
    plotting_prompt = orch.get_stage_prompt("plotting")
    assert "`images/`" in plotting_prompt
    assert "`figures/`" not in plotting_prompt

    with pytest.raises(ValueError, match="Unsupported PaperOrchestra stage"):
        orch.get_stage_prompt("invalid_stage")


def test_orchestra_agent_review_improvement_and_rollback_on_degradation(
    sample_git_repo: Path,
) -> None:
    orch = PaperOrchestra(sample_git_repo)

    # Round 1: Improvement -> creates Git checkpoint commit (with an initial file in others/)
    (sample_git_repo / "others").mkdir()
    (sample_git_repo / "others" / "results.csv").write_text("epoch,loss\n1,0.5\n", encoding="utf-8")
    (sample_git_repo / "main.tex").write_text("Good draft v1\n", encoding="utf-8")
    r1 = orch.record_review(
        verdict="improvement",
        feedback="Clearer motivation and stronger equations.",
        score=8.5,
    )
    assert r1["verdict"] == "improvement"
    assert r1["rolled_back"] is False
    assert r1["checkpoint_sha"] is not None
    assert orch.status().current_stage == "refinement"

    # Round 2: Degradation -> rolls back main.tex to Round 1 checkpoint, leaves others/ alone!
    (sample_git_repo / "main.tex").write_text("Broken degraded draft v2\n", encoding="utf-8")
    (sample_git_repo / "others" / "results.csv").write_text(
        "epoch,loss\n1,0.5\n2,0.2\n", encoding="utf-8"
    )
    (sample_git_repo / "others" / "new_run.log").write_text("run 2 ok\n", encoding="utf-8")
    r2 = orch.record_review(
        verdict="degradation",
        feedback="Introduced redundant text and dropped key theorem.",
        score=6.0,
        auto_rollback=True,
    )
    assert r2["verdict"] == "degradation"
    assert r2["rolled_back"] is True
    assert (sample_git_repo / "main.tex").read_text(encoding="utf-8") == "Good draft v1\n"
    assert (sample_git_repo / "others" / "results.csv").read_text(encoding="utf-8") == (
        "epoch,loss\n1,0.5\n2,0.2\n"
    )
    assert (sample_git_repo / "others" / "new_run.log").read_text(encoding="utf-8") == "run 2 ok\n"

    # Neutral verdict keeps changes without rollback
    r3 = orch.record_review(verdict="neutral", feedback="Minor wording polish.", score=8.5)
    assert r3["rolled_back"] is False

    # Reset orchestra state cleanly
    reset_st = orch.reset()
    assert reset_st.current_stage == "materials"
    assert reset_st.review_history == []

    # register_figure directly from materials stage advances to plotting_and_lit
    assert orch.register_figure("figures/early.pdf", "Early").current_stage == "plotting_and_lit"

    # improvement review on already-clean working tree falls back to HEAD SHA
    orch.git.commit("Commit orchestra state", add_all=True)
    clean_rev = orch.record_review(verdict="improvement", feedback="Clean check")
    assert clean_rev["checkpoint_sha"] is not None

    # corrupt state file falls back cleanly to default
    orch.state_path.write_text("not-json", encoding="utf-8")
    assert orch.status().current_stage == "materials"

    with pytest.raises(ValueError, match="Invalid verdict"):
        orch.record_review(verdict="bad", feedback="x")
