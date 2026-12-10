from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit.agent_runner import edit_prompt
from leafgit.cli import app
from leafgit.language import add_vietnamese_packages, has_vietnamese_setup, writing_rule
from leafgit.registry import PROJECT_ENV, ProjectRegistry, register_repo
from leafgit.scaffold import create_project
from leafgit.web.app import create_app

DOC = b"\\documentclass{article}\n\\begin{document}\n\\end{document}\n"


def test_rule_names_the_language() -> None:
    assert "Vietnamese" in writing_rule("vi") and "English" in writing_rule("en")
    task = {
        "file_path": "main.tex",
        "start_line": 1,
        "end_line": 1,
        "instruction": "x",
        "original_latex": "a",
    }
    assert edit_prompt(task, "vi").startswith(writing_rule("vi"))


def test_packages_are_added_once_and_only_where_safe(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    assert "no main.tex" in add_vietnamese_packages(tmp_path, "main.tex", "pdflatex")
    main.write_bytes(DOC.replace(b"\n", b"\r\n"))
    assert add_vietnamese_packages(tmp_path, "main.tex", "pdflatex") == ""
    assert b"\\usepackage[T5]{fontenc}\r\n\\usepackage[vietnamese]{babel}\r\n" in main.read_bytes()
    once = main.read_bytes()
    assert add_vietnamese_packages(tmp_path, "main.tex", "pdflatex") == ""
    assert main.read_bytes() == once and has_vietnamese_setup(tmp_path, "main.tex")
    main.write_bytes(DOC)
    assert add_vietnamese_packages(tmp_path, "main.tex", "xelatex") == ""
    assert b"fontenc" not in main.read_bytes()
    main.write_bytes(DOC + b"\\usepackage[english]{babel}\n")
    assert "options" in add_vietnamese_packages(tmp_path, "main.tex", "pdflatex")
    main.write_bytes(b"% \\documentclass{article}\n")
    assert "documentclass" in add_vietnamese_packages(tmp_path, "main.tex", "pdflatex")


@pytest.fixture
def papers(config_dir: Path, sample_git_repo: Path, monkeypatch) -> ProjectRegistry:
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(config_dir))
    for who in ("AUTHOR", "COMMITTER"):  # a CI runner has no Git identity
        monkeypatch.setenv(f"GIT_{who}_NAME", "Researcher")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "researcher@example.com")
    registry = ProjectRegistry(config_dir)
    register_repo(registry, sample_git_repo, "paper")
    registry.add_project("other", sample_git_repo.parent / "missing", "local_only")
    return registry


def test_cli_language(papers: ProjectRegistry, sample_git_repo: Path) -> None:
    run = CliRunner().invoke
    assert "English" in run(app, ["language"]).output
    assert "--add-packages" in run(app, ["language", "vi"]).output
    assert ProjectRegistry().get_project("paper").language == "vi"
    assert "are in main.tex" in run(app, ["language", "--add-packages"]).output
    assert "--add-packages" not in run(app, ["language"]).output
    assert run(app, ["language", "fr"]).exit_code == 1
    assert run(app, ["language", "-p", "ghost"]).exit_code == 1
    failed = run(app, ["language", "vi", "-p", "other", "--add-packages"])
    assert failed.exit_code == 1 and "no main.tex" in failed.output


def test_attach_pins_the_terminal_to_a_project(
    papers: ProjectRegistry, sample_git_repo: Path, tmp_path: Path, monkeypatch
) -> None:
    run = CliRunner().invoke
    shell = tmp_path / "shell"
    shell.write_text(f'#!/bin/sh\necho "$PWD:${PROJECT_ENV}" > {tmp_path}/seen\n')
    shell.chmod(0o755)
    monkeypatch.setenv("SHELL", str(shell))
    assert run(app, ["attach", "paper"]).exit_code == 0
    assert (tmp_path / "seen").read_text().strip() == f"{sample_git_repo}:paper"
    assert run(app, ["attach", "ghost"]).exit_code == 1
    assert run(app, ["attach", "other"]).exit_code == 1  # its folder is gone
    papers.set_active("paper")
    monkeypatch.setenv(PROJECT_ENV, "other")
    attached = ProjectRegistry()
    assert attached.get_project().name == "other" and attached.get_active().name == "other"
    assert ProjectRegistry().get_project("paper").name == "paper"


def test_api_and_new_project(papers: ProjectRegistry, config_dir: Path, tmp_path: Path) -> None:
    papers.set_active("paper")
    client = TestClient(create_app(config_dir=config_dir))
    assert client.get("/api/project/language").json()["language"] == "en"
    assert client.put("/api/project/language", json={"language": "vi"}).json()["packages"] is False
    done = client.put("/api/project/language", json={"language": "vi", "add_packages": True})
    assert done.json()["packages"] is True and done.json()["problem"] == ""
    assert client.put("/api/project/language", json={"language": "fr"}).status_code == 422
    create_project("bai-bao", tmp_path, config_dir, language="vi")
    assert ProjectRegistry(config_dir).get_project("bai-bao").language == "vi"
    assert has_vietnamese_setup(tmp_path / "bai-bao", "main.tex")


def test_new_refuses_another_language(papers: ProjectRegistry) -> None:
    done = CliRunner().invoke(app, ["new", "x", "--template", "article", "--language", "fr"])
    assert done.exit_code == 1 and "'en' or 'vi'" in done.output
