"""Unpack a template ZIP (e.g. an Overleaf "Download source") that nobody has checked.

Used by leafgit/scaffold.py. Nothing is written outside the folder given, links are refused,
the sizes are counted while reading (the ones a ZIP declares can lie), and files that would
run code or instruct an AI agent are left out and reported.
"""

from __future__ import annotations

import lzma
import os
import stat
import zipfile
import zlib
from pathlib import Path
from typing import IO

MAX_ZIP_BYTES = 100 * 1024 * 1024
MAX_UNPACKED_BYTES = 300 * 1024 * 1024
MAX_ENTRIES = 2000
_CHUNK = 64 * 1024

# Compared case-insensitively; names starting with "." are left out as well.
_SKIPPED_FILES = {"latexmkrc", "agent.md", "agents.md", "claude.md", "gemini.md"}
_SKIPPED_FOLDERS = {"__macosx", "skills"}


class ZipImportError(ValueError):
    """The ZIP file is refused."""


def unpack_template(source: Path | IO[bytes], dest: Path) -> list[str]:
    """Unpack into dest, which must not exist yet; returns what was left out."""
    if _size(source) > MAX_ZIP_BYTES:
        raise ZipImportError(f"The ZIP file is larger than {MAX_ZIP_BYTES // 1024**2} MB.")
    try:
        with zipfile.ZipFile(source) as archive:
            return _unpack(archive, dest)
    except ZipImportError:
        raise
    # RuntimeError: encrypted, or a compression Python cannot read.
    except (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, RuntimeError) as exc:
        raise ZipImportError(f"Cannot read the ZIP file: {exc}") from exc


def _size(source: Path | IO[bytes]) -> int:
    if isinstance(source, Path):
        if not source.is_file():
            raise ZipImportError(f"No such file: {source}")
        return source.stat().st_size
    size = source.seek(0, os.SEEK_END)
    source.seek(0)
    return size


def _parts(info: zipfile.ZipInfo) -> list[str]:
    """The path of an entry, refused when it could leave the folder or is not a plain file."""
    name = info.filename
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if name.startswith("/") or "\\" in name or ".." in parts or (parts and ":" in parts[0]):
        raise ZipImportError(f"Unsafe path in the ZIP file: {name!r}")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ZipImportError(f"The ZIP file has a link or special file: {name!r}")
    return parts


def _left_out(parts: list[str], is_dir: bool) -> str | None:
    """The leading part of the path that is not imported, or None."""
    for index, part in enumerate(parts):
        folder = is_dir or index < len(parts) - 1
        low = part.lower()
        if part.startswith(".") or low in (_SKIPPED_FOLDERS if folder else _SKIPPED_FILES):
            return "/".join(parts[: index + 1]) + ("/" if folder else "")
    return None


def _unpack(archive: zipfile.ZipFile, dest: Path) -> list[str]:
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES:
        raise ZipImportError(f"The ZIP file has more than {MAX_ENTRIES} entries.")
    wanted: list[tuple[list[str], zipfile.ZipInfo]] = []
    skipped: dict[str, None] = {}
    for info in entries:
        parts = _parts(info)
        left_out = _left_out(parts, info.is_dir())
        if left_out:
            skipped[left_out] = None
        elif parts and not info.is_dir():
            wanted.append((parts, info))
    if not wanted:
        raise ZipImportError("The ZIP file has no files to import.")
    # One folder around everything (as when a folder was zipped) is not part of the paper.
    tops = {parts[0] for parts, _ in wanted}
    if len(tops) == 1 and all(len(parts) > 1 for parts, _ in wanted):
        wanted = [(parts[1:], info) for parts, info in wanted]
    total = 0
    dest.mkdir()
    for parts, info in wanted:
        target = dest.joinpath(*parts)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as reader, target.open("xb") as writer:
                while chunk := reader.read(_CHUNK):
                    total += len(chunk)
                    if total > MAX_UNPACKED_BYTES:
                        raise ZipImportError(
                            f"The ZIP file unpacks to more than {MAX_UNPACKED_BYTES // 1024**2} MB."
                        )
                    writer.write(chunk)
        except (FileExistsError, NotADirectoryError) as exc:
            name = info.filename
            raise ZipImportError(f"The ZIP file has the same path twice: {name!r}") from exc
    return list(skipped)
