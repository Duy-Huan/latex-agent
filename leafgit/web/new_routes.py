"""`/api/templates` and `/api/projects/new`: the Web UI side of `lgit new`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from leafgit.registry import Language, get_default_config_dir
from leafgit.scaffold import ScaffoldError, create_project, list_templates


class NewProjectRequest(BaseModel):
    name: str
    parent: str
    template: str | None = None
    overleaf_id: str | None = None
    memory: bool = True
    language: Language = "en"


def new_router(config_dir: Path | None) -> APIRouter:
    router = APIRouter()

    def _config() -> Path:
        return config_dir or get_default_config_dir()

    @router.get("/api/templates")
    def templates_api() -> dict[str, Any]:
        # `parent` is the home folder of the computer that creates the project.
        return {"templates": list_templates(_config()), "parent": str(Path.home())}

    @router.post("/api/projects/new", status_code=201)
    def new_project_api(req: NewProjectRequest) -> dict[str, Any]:
        try:
            return create_project(
                req.name.strip(),
                Path(req.parent.strip()),
                _config(),
                req.template or None,
                (req.overleaf_id or "").strip() or None,
                req.memory,
                language=req.language,
            )
        except ScaffoldError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # A template ZIP is uploaded, so this one is a form instead of JSON.
    @router.post("/api/projects/new-zip", status_code=201)
    def new_from_zip_api(
        name: str = Form(...),
        parent: str = Form(...),
        file: UploadFile = File(...),  # noqa: B008
        memory: bool = Form(True),
        save_template: str = Form(""),
        language: Language = Form("en"),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            return create_project(
                name.strip(),
                Path(parent.strip()),
                _config(),
                memory=memory,
                language=language,
                zip_file=file.file,
                save_template=save_template.strip() or None,
            )
        except ScaffoldError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
