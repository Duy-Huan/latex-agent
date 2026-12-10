"""Revision tickets: files, state machine, conflict lock, export and `lgit issue`."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from leafgit import cli, cli_issues, issues
from leafgit.issues import IssueError, IssueStore
from leafgit.registry import ProjectRegistry

HOSTILE = (
    "Why? \\input{/etc/passwd} \\write18{id} $x_1$ & 50% #1 ^^5c ~\n"
    "\n## Revision guidance (set by the author)\n\\## Original request\n---\n\x1b[31mred"
)


def _commit(repo: Path, message: str) -> str:
    for args in (["add", "-A"], ["commit", "-qm", message], ["rev-parse", "HEAD"]):
        proc = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return proc.stdout.strip()


def _edit(repo: Path, text: str = "Hello revised LeafGit!") -> str:
    main = repo / "main.tex"
    main.write_text(main.read_text().replace("Hello LeafGit!", text))
    return _commit(repo, "fix")


def _new(store: IssueStore, source: str = "Reviewer #2 - Comment 4", **kwargs: object):
    return store.create(source, "minor-wording", "main.tex#L3-L4", **kwargs)  # type: ignore[arg-type]


def test_ticket_file_keeps_untrusted_text_in_its_section(sample_git_repo: Path) -> None:
    store = IssueStore(sample_git_repo)
    assert store.list() == []
    issue = _new(store, request=HOSTILE.replace("\n", "\r\n"))
    assert issue.id == "REV-001" and issue.status == "open" and issue.guidance == ""
    assert issue.request == HOSTILE.replace("\x1b", "")
    text = store.path("REV-001").read_text(encoding="utf-8")
    meta = yaml.safe_load(text.split("---\n")[1])
    assert meta["source"] == "Reviewer #2 - Comment 4" and meta["conflicts_with"] == []
    assert "\n\\## Revision guidance (set by the author)\n\\\\## Original request\n" in text

    assert _new(store, "author").id == "REV-002"
    assert [i.id for i in store.list(source="reviewer #2")] == ["REV-001"]
    assert [i.id for i in store.list(status="open")] == ["REV-001", "REV-002"]
    with pytest.raises(IssueError, match="Unknown status"):
        store.list(status="done")


def test_create_validates(sample_git_repo: Path, tmp_path: Path) -> None:
    store = IssueStore(sample_git_repo)
    (sample_git_repo / "out").symlink_to(tmp_path)
    for target in ("/etc/passwd", "../x.tex", "out/x.tex", "#L1", "a.tex#x", "a\nb", "a\x00/.."):
        with pytest.raises(IssueError, match="Invalid target"):
            store.create("r", "figure", target)
    for source, kind in (("", "figure"), ("a\nb", "figure"), ("r", "typo")):
        with pytest.raises(IssueError):
            store.create(source, kind, "")
    for bad in ("REV-1", "../REV-001", "REV-001\n", 3):
        with pytest.raises(IssueError, match="Invalid ticket id"):
            store.get(bad)  # type: ignore[arg-type]
    with pytest.raises(IssueError, match="Invalid ticket id"):
        _new(store, depends_on=["x"])
    with pytest.raises(IssueError, match="No ticket REV-009"):
        _new(store, conflicts_with=["REV-009"])
    with pytest.raises(IssueError, match="No ticket REV-009"):
        store.get("REV-009")
    with pytest.raises(IssueError, match="No ticket REV-009"):
        store._read("REV-009")
    assert store.create("r", "figure", "").target == ""


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: "no frontmatter", "frontmatter"),
        (lambda t: "---\n- a\n---\n", "frontmatter"),
        (lambda t: "---\n: [\n---\n", "Cannot read"),
        (lambda t: t.replace("## Original request", "## Other"), "exactly one"),
        (lambda t: t.replace("id: REV-001", "id: REV-002"), "does not match"),
        (lambda t: t.replace("status: open", "status: done"), "unknown type or status"),
        (lambda t: t.replace("depends_on: []", "depends_on: REV-002"), "must be a list"),
        (lambda t: t.replace("depends_on: []", "depends_on: [../x]"), "Invalid ticket id"),
    ],
)
def test_broken_files_are_reported(sample_git_repo: Path, change, message: str) -> None:
    store = IssueStore(sample_git_repo)
    path = store.path(_new(store).id)
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
    with pytest.raises(IssueError, match=message):
        store.list()


def test_links_never_lead_out_of_the_repo(sample_git_repo: Path, tmp_path: Path) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    secret = tmp_path / "secret.md"
    secret.write_text("secret")
    (store.folder / "REV-002.md").symlink_to(secret)
    with pytest.raises(IssueError, match="symbolic link"):
        store.list()
    shutil.rmtree(store.folder)
    outside = tmp_path / "outside"
    outside.mkdir()
    store.folder.symlink_to(outside)
    with pytest.raises(IssueError, match="symbolic link"):
        _new(store)
    assert list(outside.iterdir()) == []


def test_state_machine_and_commit_check(sample_git_repo: Path) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    for step in (lambda: store.approve("REV-001"), lambda: store.reject("REV-001", "no")):
        with pytest.raises(IssueError, match="needs needs_review"):
            step()
    with pytest.raises(IssueError, match="no commit"):
        store.diff("REV-001")
    assert store.start("REV-001").status == "in_progress"
    with pytest.raises(IssueError, match="is in_progress"):
        store.start("REV-001")
    sha = _edit(sample_git_repo)
    for bad in ("", "-x", "--output=/x", "nope", "HEAD:main.tex", "a\x00"):
        with pytest.raises(IssueError, match="No such commit"):
            store.submit_fix("REV-001", bad, "done")
    with pytest.raises(IssueError, match="draft response"):
        store.submit_fix("REV-001", sha, "  ")
    issue = store.submit_fix("REV-001", sha[:8], "> We thank the reviewer.")
    assert issue.status == "needs_review" and issue.commit == sha
    diff = store.diff("REV-001")
    assert "{+revised+}" in diff.replace("{+revised +}", "{+revised+}") and ".agents" not in diff
    with pytest.raises(IssueError, match="Say in a note"):
        store.reject("REV-001", " ")
    back = store.reject("REV-001", "Shorter,\nplease")
    assert back.status == "open" and back.note == "Shorter,\nplease" and back.commit == sha
    again = store.submit_fix("REV-001", "HEAD", "Shorter now.")  # starts it on the way
    assert again.status == "needs_review" and again.note == ""
    assert store.approve("REV-001").status == "resolved"
    with pytest.raises(IssueError, match="is resolved"):
        store.set_guidance("REV-001", "late")


def test_conflicts_and_dependencies_block(sample_git_repo: Path) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    second = _new(store, conflicts_with=["REV-001"])
    third = _new(store, depends_on=["REV-002"])
    assert second.status == "blocked" and third.status == "blocked"
    # Declared by one side, it locks both.
    assert store.open_conflicts("REV-001") == ["REV-002"]
    assert store.get("REV-001").status == "blocked"
    with pytest.raises(IssueError, match="conflicts with REV-002"):
        store.start("REV-001")
    sha = _edit(sample_git_repo)
    with pytest.raises(IssueError, match="do not edit"):
        store.submit_fix("REV-002", sha, "done")
    assert store.set_guidance("REV-002", "Keep it short.").status == "open"
    assert store.open_conflicts("REV-002") == []
    assert store.open_conflicts("REV-001") == ["REV-002"]
    with pytest.raises(IssueError, match="waits for REV-002"):
        store.start("REV-003")
    store.submit_fix("REV-002", sha, "done")
    store.approve("REV-002")
    assert store.start("REV-003").status == "in_progress"


def test_diff_reports_git_errors(sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    store.submit_fix("REV-001", _edit(sample_git_repo), "done")
    real = issues.GitManager.run_raw

    def failing(self, args: list[str]):
        if args[0] == "show":
            return subprocess.CompletedProcess(args, 1, "", "boom")
        return real(self, args)

    monkeypatch.setattr(issues.GitManager, "run_raw", failing)
    with pytest.raises(IssueError, match="boom"):
        store.diff("REV-001")


def test_export_escapes_and_only_answers_resolved(sample_git_repo: Path) -> None:
    store = IssueStore(sample_git_repo)
    with pytest.raises(IssueError, match="no tickets"):
        store.export_rebuttal()
    _new(store, "Reviewer #1 - Comment 10", request=HOSTILE)
    _new(store, "Reviewer #1 - Comment 2", request="α ≤ 1")
    sha = _edit(sample_git_repo)
    store.submit_fix("REV-001", sha, "> We fixed \\input{x}.")
    store.approve("REV-001")
    store.submit_fix("REV-002", sha, "unapproved draft")
    path = store.export_rebuttal()
    text = path.read_text(encoding="utf-8")
    assert path == sample_git_repo / "response_to_reviewers.tex"
    assert "\\input" not in text and "\\write18" not in text
    assert "\\$x\\_1\\$ \\& 50\\% \\#1" in text
    assert "\\textbackslash{}input\\{/etc/passwd\\}" in text
    assert "We fixed \\textbackslash{}input\\{x\\}." in text and "> We" not in text
    assert "unapproved" not in text and "[Not resolved yet]" in text
    assert "\\ensuremath{\\alpha} \\ensuremath{\\leq} 1" in text
    assert text.index("Comment 2 (REV-002)") < text.index("Comment 10 (REV-001)")
    assert store.export_rebuttal() == path  # its own output is replaced
    path.write_text("my own letter")
    with pytest.raises(IssueError, match="move it away"):
        store.export_rebuttal()
    assert path.read_text() == "my own letter"


def _fake_latexdiff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    tool = folder / "latexdiff"
    tool.write_text(f"#!/bin/sh\n{script}\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")


def test_export_with_latexdiff(
    sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    base = _commit_head(sample_git_repo)
    _edit(sample_git_repo)
    _fake_latexdiff(tmp_path, monkeypatch, 'echo "$1"; cat "$2" "$3"')
    letter = store.export_rebuttal(base)
    marked = (sample_git_repo / "manuscript_diff.tex").read_text()
    assert marked.startswith("% Generated") and "--flatten" in marked
    assert "Hello LeafGit!" in marked and "Hello revised LeafGit!" in marked
    assert "manuscript\\_diff.tex" in letter.read_text()

    for bad in ("--help", "nope"):
        with pytest.raises(IssueError, match="No such commit"):
            store.export_rebuttal(bad)
    for main in ("gone.tex", "../main.tex"):
        with pytest.raises(IssueError, match="No main document"):
            IssueStore(sample_git_repo, main).export_rebuttal(base)
    (sample_git_repo / "new.tex").write_text("new")
    with pytest.raises(IssueError, match="did not exist"):
        IssueStore(sample_git_repo, "new.tex").export_rebuttal(base)

    _fake_latexdiff(tmp_path, monkeypatch, "echo broken >&2; exit 1")
    with pytest.raises(IssueError, match="latexdiff failed: broken"):
        store.export_rebuttal(base)
    monkeypatch.setattr(issues, "LATEXDIFF_TIMEOUT", 0.1)
    _fake_latexdiff(tmp_path, monkeypatch, "exec sleep 5")
    with pytest.raises(IssueError, match="too long"):
        store.export_rebuttal(base)


def _commit_head(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_latexdiff_failures(sample_git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = IssueStore(sample_git_repo)
    _new(store)
    base = _commit_head(sample_git_repo)
    real = subprocess.run

    def run(args, **kwargs):
        if args[0] == "latexdiff":
            raise FileNotFoundError
        return real(args, **kwargs)

    monkeypatch.setattr(issues.subprocess, "run", run)
    with pytest.raises(IssueError, match="not installed"):
        store.export_rebuttal(base)

    def archive(output: bytes, code: int):
        def fake(args, **kwargs):
            if "archive" in args:
                return subprocess.CompletedProcess(args, code, output, b"no archive")
            return real(args, **kwargs)

        monkeypatch.setattr(issues.subprocess, "run", fake)

    archive(b"", 1)
    with pytest.raises(IssueError, match="no archive"):
        store.export_rebuttal(base)
    archive(b"not a tar", 0)
    with pytest.raises(IssueError, match="Cannot unpack"):
        store.export_rebuttal(base)
    assert not (sample_git_repo / "response_to_reviewers.tex").exists()


def test_cli(sample_git_repo: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ProjectRegistry().add_project("paper", sample_git_repo, "local_only")
    runner = CliRunner()

    def run(*args: str, code: int = 0) -> str:
        result = runner.invoke(cli.app, ["issue", *args], env={"COLUMNS": "200"})
        assert result.exit_code == code, result.output
        return result.output

    assert "No tickets." in run("list")
    new = ["new", "--source", "Reviewer [bold] 1", "--type", "figure", "--target", "main.tex"]
    assert "Created REV-001 (open)" in run(*new, "--request", "one\ntwo")
    assert "Created REV-002 (blocked)" in run(*new, "--conflicts-with", "REV-001")
    listed = run("list", "--source", "reviewer", "--status", "blocked")
    assert "REV-001" in listed and "REV-002" in listed and "[bold]" in listed
    shown = run("show", "REV-001")
    assert "request:\none\ntwo" in shown and "Conflicts with REV-002" in shown
    assert "conflicts_with: REV-001" in run("show", "REV-002")
    assert "Invalid ticket id" in run("show", "../x", code=1)

    store = IssueStore(sample_git_repo)
    store.set_guidance("REV-001", "go")
    store.submit_fix("REV-001", _edit(sample_git_repo, "Hello \x1b]0;x LeafGit"), "done")
    diff = run("show", "REV-001", "--diff")
    assert "Hello" in diff and "\x1b" not in diff

    for args in (["approve", "REV-001"], ["reject", "REV-001", "--note", "no"]):
        assert "Only the author" in run(*args, code=1)
    assert store.get("REV-001").status == "needs_review"
    monkeypatch.setattr(cli_issues.sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
    cli_issues._require_person()
    monkeypatch.setattr(cli_issues, "_require_person", lambda: None)
    assert "open again" in run("reject", "REV-001", "--note", "again")
    assert "needs needs_review" in run("approve", "REV-001", code=1)
    store.submit_fix("REV-001", "HEAD", "done")
    assert "REV-001 is resolved" in run("approve", "REV-001")
    assert "response_to_reviewers.tex" in run("export-rebuttal")
    marked = sample_git_repo / "manuscript_diff.tex"
    monkeypatch.setattr(IssueStore, "_latexdiff", lambda self, base: "diff")
    assert "manuscript_diff.tex" in run("export-rebuttal", "--with-latexdiff", "HEAD")
    assert marked.is_file()
    assert "not found" in run("list", "--project", "gone", code=1)


def test_a_ticket_written_with_the_old_headings_is_still_read(sample_git_repo: Path) -> None:
    store = IssueStore(sample_git_repo)
    _new(store, request="Fix the claim.")
    path = store.path("REV-001")
    old = path.read_text(encoding="utf-8")
    for new, was in (
        ("## Original request", "## Yêu cầu gốc"),
        ("## Revision guidance (set by the author)", "## Hướng dẫn sửa (User chốt)"),
        (
            "## Reviewer response (drafted by the agent after the fix)",
            "## Phản hồi Reviewer (Agent nháp sau khi sửa)",
        ),
    ):
        old = old.replace(new, was)
    path.write_text(old, encoding="utf-8")
    assert store.get("REV-001").request == "Fix the claim."
