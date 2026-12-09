"""Package `vscode-extension/` as a `.vsix` without vsce, so it works offline.

A .vsix is a zip with `extension/` (the files), `[Content_Types].xml` and
`extension.vsixmanifest`. The extension is plain JavaScript: nothing to compile.
"""

from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

SKIP_DIRS = {"node_modules", "test", ".git"}
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/Content-Types">'
    '<Default Extension=".json" ContentType="application/json"/>'
    '<Default Extension=".js" ContentType="application/javascript"/>'
    '<Default Extension=".md" ContentType="text/markdown"/>'
    '<Default Extension=".vsixmanifest" ContentType="text/xml"/>'
    "</Types>"
)


class VsixError(Exception):
    """The extension sources are not there."""


def source_dir() -> Path:
    """`LEAFGIT_VSCODE_DIR`, else `vscode-extension/` next to the package (repo or RPM)."""
    override = os.environ.get("LEAFGIT_VSCODE_DIR")
    return Path(override) if override else Path(__file__).resolve().parents[1] / "vscode-extension"


def manifest(root: Path) -> dict[str, str]:
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VsixError("The VS Code extension is not installed with LeafGit.") from exc
    return {
        "publisher": data["publisher"],
        "name": data["name"],
        "version": data["version"],
        "display": data.get("displayName", data["name"]),
        "description": data.get("description", ""),
        "engine": data["engines"]["vscode"],
    }


def build(root: Path | None = None) -> tuple[str, bytes]:
    """(file name, bytes) of the package."""
    root = root or source_dir()
    meta = manifest(root)
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">'
        f'<Metadata><Identity Language="en-US" Id={quoteattr(meta["name"])} '
        f"Version={quoteattr(meta['version'])} Publisher={quoteattr(meta['publisher'])}/>"
        f"<DisplayName>{quoteattr(meta['display'])[1:-1]}</DisplayName>"
        f'<Description xml:space="preserve">{quoteattr(meta["description"])[1:-1]}</Description>'
        "</Metadata>"
        '<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code" '
        f"Version={quoteattr(meta['engine'])}/></Installation>"
        "<Dependencies/>"
        '<Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" '
        'Addressable="true"/></Assets></PackageManifest>'
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("extension.vsixmanifest", xml)
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if path.is_file() and not SKIP_DIRS.intersection(rel.parts):
                z.write(path, f"extension/{rel.as_posix()}")
    return f"{meta['name']}-{meta['version']}.vsix", out.getvalue()
