"""`lgit new`, registered by leafgit/cli.py."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from leafgit.registry import get_default_config_dir
from leafgit.scaffold import ScaffoldError, create_project, list_templates

console = Console()


def new_cmd(
    name: str = typer.Argument(..., help="Project and folder name."),
    template: str | None = typer.Option(None, "--template", "-t", help="Template name."),
    overleaf_id: str | None = typer.Option(
        None, "--from-overleaf", help="Copy an Overleaf project you already have (its ID)."
    ),
    parent: Path = typer.Option(Path("."), "--parent", help="Folder to create it in."),
    memory: bool = typer.Option(True, "--with-memory/--no-memory", help="Agent memory files."),
) -> None:
    """Create a new paper project on branch dev and make it the active one."""
    config_dir = get_default_config_dir()
    if not template and not overleaf_id:
        console.print("Give --template <name> or --from-overleaf <ID>. Templates:")
        for item in list_templates(config_dir):
            console.print(f"  {item['name']} ({item['source']})", markup=False)
        raise typer.Exit(code=1)
    try:
        done = create_project(
            name, parent.expanduser().resolve(), config_dir, template, overleaf_id, memory
        )
    except ScaffoldError as exc:
        console.print(f"Error: {exc}", markup=False, soft_wrap=True)
        raise typer.Exit(code=1) from exc
    console.print(
        f"Created '{done['name']}' in {done['path']} on branch {done['branch']}.",
        markup=False,
        soft_wrap=True,
    )
    if overleaf_id:
        console.print(
            f"Not linked yet. To sync it: lgit link overleaf {overleaf_id} -p {done['name']}",
            markup=False,
            soft_wrap=True,
        )
