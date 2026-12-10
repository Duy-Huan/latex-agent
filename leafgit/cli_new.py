"""`lgit new`, registered by leafgit/cli.py."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from leafgit.language import LANGUAGES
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
    language: str = typer.Option("en", "--language", help="Language of the paper: en or vi."),
    from_zip: Path | None = typer.Option(
        None, "--from-zip", help="Use a template ZIP, e.g. downloaded from Overleaf."
    ),
    save_template: str | None = typer.Option(
        None, "--save-template", help="Also keep the ZIP as your template of this name."
    ),
) -> None:
    """Create a new paper project on branch dev and make it the active one."""
    config_dir = get_default_config_dir()
    if language not in LANGUAGES:
        console.print("Error: the language is 'en' or 'vi'.", markup=False)
        raise typer.Exit(code=1)
    if not template and not overleaf_id and not from_zip:
        console.print(
            "Give --template <name>, --from-zip <file> or --from-overleaf <ID>. Templates:"
        )
        for item in list_templates(config_dir):
            tags = ", ".join([item["source"], *item.get("tags", [])])
            console.print(f"  {item['name']} ({tags})", markup=False)
        raise typer.Exit(code=1)
    try:
        done = create_project(
            name,
            parent.expanduser().resolve(),
            config_dir,
            template,
            overleaf_id,
            memory,
            zip_file=from_zip.expanduser().resolve() if from_zip else None,
            save_template=save_template,
            language=language,
        )
    except ScaffoldError as exc:
        console.print(f"Error: {exc}", markup=False, soft_wrap=True)
        raise typer.Exit(code=1) from exc
    console.print(
        f"Created '{done['name']}' in {done['path']} on branch {done['branch']}.",
        markup=False,
        soft_wrap=True,
    )
    if done.get("skipped"):
        console.print(
            f"Left out of the ZIP: {', '.join(done['skipped'])}", markup=False, soft_wrap=True
        )
    if save_template:
        console.print(f"Saved as template '{save_template}'.", markup=False)
    if overleaf_id:
        console.print(
            f"Not linked yet. To sync it: lgit link overleaf {overleaf_id} -p {done['name']}",
            markup=False,
            soft_wrap=True,
        )
