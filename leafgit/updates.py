"""New releases: look for one, and install its RPM with dnf."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

from leafgit import __version__, server
from leafgit.desktop import Desktop

REPOSITORY = "Duy-Huan/leafgit"
RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
DOWNLOADS = f"https://github.com/{REPOSITORY}/releases/download"
MAX_RPM = 200 * 1024 * 1024
CHECK_EVERY = 24 * 3600


class UpdateError(Exception):
    """A problem to show the user."""


def version_tuple(text: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", text):
        raise UpdateError(f"Unexpected version: {text!r}")
    return tuple(map(int, text.split(".")))


def latest_release() -> tuple[str, str, str]:
    """Version of the newest release, the page describing it and the sha256 of its RPM."""
    request = urllib.request.Request(RELEASE_API, headers={"User-Agent": "LeafGit"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read(1_000_000))
        version = str(data["tag_name"]).removeprefix("v")
        version_tuple(version)
        digests = {a["name"]: str(a.get("digest") or "") for a in data.get("assets", [])}
        notes = str(data.get("html_url", ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise UpdateError(f"Could not ask GitHub: {exc}") from exc
    digest = digests.get(rpm_name(version), "").removeprefix("sha256:")
    return version, notes, digest


def rpm_name(version: str) -> str:
    return f"leafgit-{version}-1.noarch.rpm"


def check(config_dir: Path | None = None) -> bool:
    """Record for the Web UI whether a newer release exists."""
    desktop = Desktop(config_dir)
    info = {"latest": "", "notes": "", "available": False}
    try:
        version, notes, _ = latest_release()
        info = {
            "latest": version,
            "notes": notes,
            "available": version_tuple(version) > version_tuple(__version__),
        }
    except UpdateError as exc:
        desktop.set_status("version", "error", str(exc), **info)
        return False
    desktop.set_status("version", "success", "", **info)
    return bool(info["available"])


def download(version: str, digest: str, folder: Path) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise UpdateError(f"Release {version} has no checksum for {rpm_name(version)}.")
    address = f"{DOWNLOADS}/v{version}/{rpm_name(version)}"
    try:
        with urllib.request.urlopen(address, timeout=300) as response:
            content = response.read(MAX_RPM + 1)
    except OSError as exc:
        raise UpdateError(f"Download failed: {exc}") from exc
    if len(content) > MAX_RPM or hashlib.sha256(content).hexdigest() != digest:
        raise UpdateError("The downloaded file does not match the release; nothing installed.")
    target = folder / rpm_name(version)
    target.write_bytes(content)
    return target


def update(say: Callable[[str], None]) -> None:
    """Install the newest release and restart the server if it was running."""
    if not server.is_installed():
        raise UpdateError("This is a development checkout; update it with git.")
    version, _, digest = latest_release()
    if version_tuple(version) <= version_tuple(__version__):
        say(f"{__version__} is the newest version.")
        return
    if not sys.stdin.isatty():
        raise UpdateError("Run `lgit update` in a terminal: dnf asks for your password.")
    with tempfile.TemporaryDirectory() as tmp:
        say(f"Downloading {version}...")
        package = download(version, digest, Path(tmp))
        state = server.running()
        server.down()
        installed = subprocess.run(["sudo", "dnf", "install", str(package)], check=False)
    if state:
        # The new files, not the modules this process already holds.
        subprocess.run(["/usr/bin/lgit", "up", "--port", str(state["port"])], check=False)
    if installed.returncode != 0:
        raise UpdateError(f"dnf did not install {version}; {__version__} is still in use.")
    say(f"Updated to {version}.")
