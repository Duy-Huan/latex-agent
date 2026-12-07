"""Command-line interface (`lgit`) for LeafGit."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from leafgit.compiler import LatexCompiler
from leafgit.event_bus import EventBus, SyncEvent
from leafgit.git_ops import GitManager
from leafgit.mcp_server import run_mcp_server
from leafgit.overleaf_wrapper import OverleafClient, OverleafError
from leafgit.registry import (
    LatexEngine,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    ProjectRegistry,
)

app = typer.Typer(
    name="lgit",
    help="LeafGit: Local-first LaTeX authoring, GitHub version control, and Overleaf Free sync.",
    no_args_is_help=True,
)
project_app = typer.Typer(help="Manage registered local LaTeX paper repositories.")
app.add_typer(project_app, name="project")

bib_app = typer.Typer(help="Manage and normalize BibTeX references via Google Scholar.")
app.add_typer(bib_app, name="bib")

console = Console()


@project_app.command("add")
def project_add(
    name: str = typer.Argument(..., help="Short project alias (e.g. icml2026)."),
    local_path: Path = typer.Argument(..., help="Path to local GitHub LaTeX repository."),
    overleaf_id: str = typer.Option(..., "--overleaf-id", help="Overleaf project ID."),
    main_tex: str = typer.Option("main.tex", "--main-tex", help="Main .tex entry file."),
    engine: str = typer.Option("pdflatex", "--engine", help="pdflatex|xelatex|lualatex|latexmk"),
) -> None:
    """Register a local GitHub LaTeX repo linked to an Overleaf project."""
    reg = ProjectRegistry()
    try:
        proj = reg.add_project(
            name=name,
            local_path=local_path,
            overleaf_id=overleaf_id,
            main_tex=main_tex,
            engine=cast(LatexEngine, engine),
        )
    except ProjectAlreadyExistsError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Added project '{proj.name}'[/green] -> {proj.local_path}")


@project_app.command("list")
def project_list() -> None:
    """List all registered LaTeX projects."""
    reg = ProjectRegistry()
    projects = reg.list_projects()
    active = reg.get_active()
    if not projects:
        console.print("No projects registered. Use `lgit project add` to register one.")
        return
    table = Table(title="LeafGit Projects")
    table.add_column("Active")
    table.add_column("Name")
    table.add_column("Overleaf ID")
    table.add_column("Engine")
    table.add_column("Local Path")
    for proj in projects:
        marker = "*" if active and active.name == proj.name else ""
        table.add_row(marker, proj.name, proj.overleaf_id, proj.engine, proj.local_path)
    console.print(table)


@project_app.command("use")
def project_use(name: str = typer.Argument(..., help="Project name to activate.")) -> None:
    """Switch the active project."""
    reg = ProjectRegistry()
    try:
        proj = reg.set_active(name)
    except ProjectNotFoundError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Active project set to '{proj.name}'[/green]")


@project_app.command("remove")
def project_remove(name: str = typer.Argument(..., help="Project name to remove.")) -> None:
    """Unregister a project from LeafGit (does not delete local files)."""
    reg = ProjectRegistry()
    try:
        reg.remove_project(name)
    except ProjectNotFoundError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[yellow]Removed project '{name}'[/yellow]")


@bib_app.command("list")
def bib_list(
    bib_file: str = typer.Option("refs.bib", "--bib", "-b", help="Relative path to .bib file."),
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
) -> None:
    """List parsed BibTeX references with Google Scholar links."""
    from leafgit.bib_manager import BibManager

    proj = ProjectRegistry().get_project(project)
    entries = BibManager().list_entries(proj.path / bib_file)
    if not entries:
        console.print(f"No references found in '{bib_file}'.")
        return
    table = Table(title=f"References ({bib_file})")
    table.add_column("Cite Key")
    table.add_column("Year")
    table.add_column("Title")
    table.add_column("Venue")
    table.add_column("Google Scholar")
    for e in entries:
        table.add_row(e.cite_key, e.year, e.title, e.venue, e.scholar_url)
    console.print(table)


@bib_app.command("search")
def bib_search(
    query: str = typer.Argument(..., help="Paper title, author, or DOI to look up."),
    add: bool = typer.Option(False, "--add", help="Append fetched BibTeX to the .bib file."),
    bib_file: str = typer.Option("refs.bib", "--bib", "-b", help="Target .bib file."),
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    proxy: str | None = typer.Option(None, "--proxy", help="Optional HTTP/SOCKS proxy URL."),
) -> None:
    """Fetch official BibTeX from Google Scholar (Cite -> BibTeX)."""
    from leafgit.bib_manager import BibManager, ScholarBibClient, ScholarError

    client = ScholarBibClient(proxy=proxy)
    try:
        res = client.search_and_fetch_bibtex(query)
    except ScholarError as exc:
        console.print(f"[red]Google Scholar error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    if res is None:
        console.print("[yellow]No matching paper found on Google Scholar.[/yellow]")
        raise typer.Exit(code=1)
    console.print(res.bibtex)
    console.print(f"[cyan]Scholar URL:[/cyan] {res.scholar_url}")
    if add:
        proj = ProjectRegistry().get_project(project)
        entry = BibManager(scholar_client=client).add_entry(proj.path / bib_file, res.bibtex)
        console.print(f"[green]Added '{entry.cite_key}' to {bib_file}[/green]")


@bib_app.command("normalize")
def bib_normalize(
    bib_file: str = typer.Option("refs.bib", "--bib", "-b", help="Target .bib file."),
    no_scholar: bool = typer.Option(False, "--no-scholar", help="Format locally without Scholar."),
    cite_key: str | None = typer.Option(None, "--key", "-k", help="Only normalize this cite key."),
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    proxy: str | None = typer.Option(None, "--proxy", help="Optional HTTP/SOCKS proxy URL."),
) -> None:
    """Normalize and synchronize .bib references against Google Scholar."""
    from leafgit.bib_manager import BibManager, ScholarBibClient, ScholarError

    proj = ProjectRegistry().get_project(project)
    mgr = BibManager(scholar_client=ScholarBibClient(proxy=proxy))
    try:
        report = mgr.normalize_file(
            proj.path / bib_file,
            sync_scholar=not no_scholar,
            cite_key=cite_key,
        )
    except ScholarError as exc:
        console.print(f"[red]Google Scholar error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]Normalized {report['total']} reference(s)[/green] "
        f"(Scholar-synced: {len(report['updated'])})"
    )


@app.command("login")
def login(
    cookie: str = typer.Option(..., "--cookie", help="Overleaf overleaf_session2 cookie value."),
) -> None:
    """Authenticate overleaf-cli using an Overleaf session cookie."""
    client = OverleafClient()
    try:
        client.login_cookie(cookie)
    except OverleafError as exc:
        console.print(f"[red]Login failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print("[green]Overleaf session saved successfully.[/green]")


@app.command("status")
def status() -> None:
    """Show active project, Git working tree status, and Overleaf session health."""
    reg = ProjectRegistry()
    active = reg.get_active()
    session_ok = OverleafClient().check_session()
    console.print(
        f"Overleaf session: {'[green]valid[/green]' if session_ok else '[red]expired[/red]'}"
    )
    if active is None:
        console.print("Active project: [yellow]none[/yellow]")
        return
    gm = GitManager(active.path)
    st = gm.status()
    console.print(f"Active project: [bold]{active.name}[/bold] ({active.local_path})")
    console.print(f"Git branch: {st.branch} | clean={st.clean}")


@app.command("pull")
def pull(
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    no_backup: bool = typer.Option(False, "--no-backup", help="Skip Git auto-backup before pull."),
) -> None:
    """Auto-backup local Git repo and pull latest files from Overleaf."""
    proj = ProjectRegistry().get_project(project)
    gm = GitManager(proj.path)
    backup_sha = None if no_backup else gm.auto_backup("pre-pull")
    if backup_sha:
        console.print(f"[cyan]Created Git auto-backup commit {backup_sha}[/cyan]")
    files = OverleafClient().pull(proj.overleaf_id, proj.path)
    EventBus().publish_sync(
        SyncEvent(
            event_type="overleaf_pull",
            project=proj.name,
            message=f"CLI pulled {len(files)} file(s)",
            payload={"files": files, "backup_commit": backup_sha},
        )
    )
    console.print(f"[green]Pulled {len(files)} file(s) from Overleaf into '{proj.name}'.[/green]")


@app.command("push")
def push(
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    message: str = typer.Option(
        "chore(leafgit): sync paper", "--message", "-m", help="Commit msg."
    ),
    no_github: bool = typer.Option(False, "--no-github", help="Skip git push to GitHub."),
) -> None:
    """Commit local changes, optionally push to GitHub, and push files to Overleaf."""
    proj = ProjectRegistry().get_project(project)
    gm = GitManager(proj.path)
    commit_sha = gm.commit(message, add_all=True)
    if not no_github:
        gm.push()
    files = OverleafClient().push(proj.overleaf_id, proj.path)
    EventBus().publish_sync(
        SyncEvent(
            event_type="overleaf_push",
            project=proj.name,
            message=f"CLI pushed {len(files)} file(s)",
            payload={"files": files, "commit": commit_sha},
        )
    )
    console.print(f"[green]Pushed {len(files)} file(s) to Overleaf for '{proj.name}'.[/green]")


@app.command("compile")
def compile_cmd(
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    engine: str | None = typer.Option(None, "--engine", "-e", help="Override LaTeX engine."),
) -> None:
    """Compile the active LaTeX project locally using TeX Live."""
    proj = ProjectRegistry().get_project(project)
    res = LatexCompiler().compile(proj.path, main_tex=proj.main_tex, engine=engine or proj.engine)
    EventBus().publish_sync(
        SyncEvent(
            event_type="compile_finished",
            project=proj.name,
            message="CLI compile succeeded" if res.success else "CLI compile failed",
            payload={"success": res.success, "duration_ms": res.duration_ms},
        )
    )
    if not res.success:
        for err in res.errors:
            console.print(
                f"[red]ERROR[/red] ({err.file or proj.main_tex}:{err.line or '?'}): {err.message}"
            )
        raise typer.Exit(code=1)
    console.print(f"[green]Compiled successfully[/green] -> {res.pdf_path} ({res.duration_ms}ms)")


@app.command("sync")
def sync(
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    direction: str = typer.Option("3way", "--direction", "-d", help="3way|pull|push|both"),
    message: str = typer.Option("chore(leafgit): sync", "--message", "-m", help="Commit message."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview incremental sync changes only."),
    no_github: bool = typer.Option(False, "--no-github", help="Skip pushing merged branch."),
) -> None:
    """Bidirectional sync (default: safe 3-way Git merge) between GitHub repo and Overleaf."""
    if direction not in {"3way", "pull", "push", "both"}:
        console.print(f"[red]Invalid direction '{direction}'. Use 3way, pull, push, or both.[/red]")
        raise typer.Exit(code=1)
    if dry_run:
        from leafgit.sync_engine import SyncEngine

        proj = ProjectRegistry().get_project(project)
        plan = SyncEngine(proj.path, proj.overleaf_id, proj.name).dry_run_plan()
        console.print(f"[bold cyan]Dry-Run Sync Plan ({proj.name})[/bold cyan]")
        console.print(f"  Push to Overleaf ({len(plan.to_push)}): {plan.to_push}")
        console.print(
            f"  Delete on Overleaf ({len(plan.to_delete_remote)}): {plan.to_delete_remote}"
        )
        console.print(f"  Only on Overleaf ({len(plan.only_remote)}): {plan.only_remote}")
        return
    if direction == "3way":
        from leafgit.sync_engine import SyncEngine

        proj = ProjectRegistry().get_project(project)
        report = SyncEngine(proj.path, proj.overleaf_id, proj.name).sync_bidirectional(
            push_github=not no_github
        )
        if report.status == "conflict":
            console.print(f"[red]CONFLICT:[/red] {report.message}")
            raise typer.Exit(code=1)
        console.print(f"[green]{report.message}[/green]")
        return
    if direction in {"pull", "both"}:
        pull(project=project, no_backup=False)
    if direction in {"push", "both"}:
        push(project=project, message=message, no_github=no_github)


@app.command("daemon")
def daemon_cmd(
    interval: int = typer.Option(300, "--interval", "-i", help="Sync interval in seconds."),
    once: bool = typer.Option(False, "--once", help="Run a single auto-sync cycle and exit."),
    no_github: bool = typer.Option(False, "--no-github", help="Skip GitHub push during sync."),
) -> None:
    """Run the background Auto-Sync Daemon (3-way merge Git <-> Overleaf)."""
    import time

    from leafgit.sync_engine import AutoSyncDaemon

    daemon = AutoSyncDaemon()
    daemon.push_github = not no_github
    if once:
        report = daemon.run_once(push_github=not no_github)
        console.print(
            f"[green]{report.message}[/green]" if report else "[yellow]No active project.[/yellow]"
        )
        return
    console.print(f"[cyan]Starting LeafGit Auto-Sync Daemon (every {interval}s)...[/cyan]")
    while True:
        report = daemon.run_once(push_github=not no_github)
        if report:
            console.print(f"[{report.status}] {report.message}")
        time.sleep(interval)


@app.command("monitor")
def monitor(
    project: str | None = typer.Option(None, "--project", "-p", help="Target project name."),
    events: int = typer.Option(10, "--events", "-n", help="Number of recent sync events to show."),
) -> None:
    """Display sync status dashboard, Git worktree <-> Overleaf parity, and GitTree graph."""
    proj = ProjectRegistry().get_project(project)
    gm = GitManager(proj.path)
    st = gm.status()

    console.print(f"[bold green]LeafGit Sync Monitor[/bold green] — [bold]{proj.name}[/bold]")
    console.print(
        f"Git Branch: [cyan]{st.branch}[/cyan] | "
        f"Worktree: {'[green]clean[/green]' if st.clean else '[yellow]modified[/yellow]'} "
        f"(M:{len(st.modified)} S:{len(st.staged)} ?:{len(st.untracked)})"
    )

    try:
        parity = OverleafClient().check_parity(proj.overleaf_id, proj.path)
        parity_label = (
            "[green]In Sync (1-to-1 Parity)[/green]"
            if parity.in_sync
            else f"[yellow]Diverged (local:+{len(parity.only_local)} "
            f"remote:+{len(parity.only_remote)})[/yellow]"
        )
        console.print(f"Overleaf Parity: {parity_label} | matched={len(parity.matched)}")
    except OverleafError as exc:
        console.print(f"Overleaf Parity: [red]Session expired / unavailable[/red] ({exc})")

    console.print("\n[bold]GitTree Commit Graph:[/bold]")
    for entry in gm.graph(limit=10):
        refs = f" [cyan]({entry['refs']})[/cyan]" if entry["refs"] else ""
        console.print(
            f"  [green]{entry['graph']}[/green][yellow]{entry['sha']}[/yellow]"
            f"{refs} {entry['message']} [dim]({entry['date']})[/dim]"
        )

    recent = EventBus().recent_events(limit=events)
    if recent:
        table = Table(title="Recent Sync Events")
        table.add_column("Event")
        table.add_column("Project")
        table.add_column("Message")
        for ev in reversed(recent):
            table.add_row(ev.event_type, ev.project or "-", ev.message)
        console.print(table)


@app.command("ui")
def ui(
    host: str = typer.Option("0.0.0.0", "--host", help="Bind host."),
    port: int = typer.Option(8765, "--port", help="Bind port."),
) -> None:
    """Start the LeafGit Web IDE & Sync Dashboard server."""
    uvicorn.run("leafgit.web.app:app", host=host, port=port, reload=False)


@app.command("mcp")
def mcp_cmd() -> None:
    """Start the LeafGit FastMCP server over stdio."""
    run_mcp_server()


def main() -> None:
    """Console script entrypoint for `lgit`."""
    app()
