"""TDD tests for leafgit.registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from leafgit.registry import (
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    ProjectRegistry,
    get_default_config_dir,
)


def test_default_config_dir_uses_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom = tmp_path / "custom_cfg"
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(custom))
    assert get_default_config_dir() == custom


def test_default_config_dir_fallback_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LEAFGIT_CONFIG_DIR", raising=False)
    assert get_default_config_dir() == Path.home() / ".config" / "leafgit"


def test_empty_registry_loads_cleanly(config_dir: Path) -> None:
    reg = ProjectRegistry(config_dir=config_dir)
    assert reg.list_projects() == []
    assert reg.get_active() is None
    with pytest.raises(ProjectNotFoundError):
        reg.get_project()


def test_add_list_switch_remove_projects(config_dir: Path, tmp_path: Path) -> None:
    p1 = tmp_path / "paper1"
    p2 = tmp_path / "paper2"
    p1.mkdir()
    p2.mkdir()

    reg = ProjectRegistry(config_dir=config_dir)
    proj1 = reg.add_project(
        name="icml2026",
        local_path=p1,
        overleaf_id="ol_111",
        main_tex="paper.tex",
        engine="xelatex",
    )
    assert proj1.name == "icml2026"
    assert proj1.overleaf_id == "ol_111"
    assert proj1.main_tex == "paper.tex"
    assert proj1.engine == "xelatex"
    # First added project automatically becomes active
    assert reg.get_active() is not None
    assert reg.get_active().name == "icml2026"

    # Duplicate name raises
    with pytest.raises(ProjectAlreadyExistsError):
        reg.add_project(name="icml2026", local_path=p1, overleaf_id="ol_dup")

    # Add second project; active stays first
    reg.add_project(name="thesis", local_path=p2, overleaf_id="ol_222")
    assert len(reg.list_projects()) == 2
    assert reg.get_active() is not None
    assert reg.get_active().name == "icml2026"

    # Switch active
    switched = reg.set_active("thesis")
    assert switched.name == "thesis"
    assert reg.get_project().name == "thesis"
    assert reg.get_project("icml2026").name == "icml2026"

    # Reload from disk persists state
    reg2 = ProjectRegistry(config_dir=config_dir)
    assert reg2.get_active() is not None
    assert reg2.get_active().name == "thesis"
    assert len(reg2.list_projects()) == 2

    # Remove active project selects next available
    reg2.remove_project("thesis")
    assert reg2.get_active() is not None
    assert reg2.get_active().name == "icml2026"

    # Remove last project sets active to None
    reg2.remove_project("icml2026")
    assert reg2.get_active() is None
    assert reg2.list_projects() == []


def test_registry_not_found_errors(config_dir: Path) -> None:
    reg = ProjectRegistry(config_dir=config_dir)
    with pytest.raises(ProjectNotFoundError):
        reg.set_active("nonexistent")
    with pytest.raises(ProjectNotFoundError):
        reg.remove_project("nonexistent")
    with pytest.raises(ProjectNotFoundError):
        reg.get_project("nonexistent")


def test_registry_handles_empty_yaml_file(config_dir: Path) -> None:
    (config_dir / "projects.yaml").write_text("", encoding="utf-8")
    reg = ProjectRegistry(config_dir=config_dir)
    assert reg.list_projects() == []
    assert reg.get_active() is None


def test_registry_defaults_to_default_config_dir(config_dir: Path) -> None:
    reg = ProjectRegistry()
    assert reg.config_dir == config_dir
