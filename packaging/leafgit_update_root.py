#!/usr/bin/python3 -I
"""Install the newest LeafGit release. Installed as /usr/libexec/leafgit/leafgit-update-root.

It runs as root through pkexec, so it takes nothing from its caller: no arguments, no paths.
The repository is fixed, the download stays in a folder only root can write, and only a
newer `leafgit` noarch package with the digest GitHub states for it is installed.

Only the standard library is used.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

API = "https://api.github.com/repos/Duy-Huan/leafgit/releases/latest"
DOWNLOADS = "https://github.com/Duy-Huan/leafgit/releases/download/"
RPM = "/usr/bin/rpm"
DNF = "/usr/bin/dnf"
TIMEOUT = 60
MAX_BYTES = 50 * 1024 * 1024
_VERSION = re.compile(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})")
_DIGEST = re.compile(r"sha256:([0-9a-f]{64})")


class UpdateError(Exception):
    """Why nothing was installed."""


def version_tuple(text: str) -> tuple[int, ...]:
    match = _VERSION.fullmatch(text)
    if not match:
        raise UpdateError(f"Unexpected version: {text!r}")
    return tuple(int(part) for part in match.groups())


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        data = bytes(response.read(MAX_BYTES + 1))
    if len(data) > MAX_BYTES:
        raise UpdateError("The download is far larger than a LeafGit package.")
    return data


def newest_package() -> tuple[str, str, str]:
    """Version, download address and sha256 of the latest release."""
    release = json.loads(fetch(API))
    version = ".".join(map(str, version_tuple(str(release.get("tag_name")))))
    wanted = f"leafgit-{version}-1.noarch.rpm"
    for asset in release.get("assets") or []:
        if asset.get("name") != wanted:
            continue
        url = str(asset.get("browser_download_url"))
        digest = _DIGEST.fullmatch(str(asset.get("digest")))
        if not url.startswith(DOWNLOADS) or not digest:
            raise UpdateError("The release has no usable address or checksum.")
        return version, url, digest.group(1)
    raise UpdateError(f"The latest release has no {wanted}.")


def installed_version() -> str:
    cmd = [RPM, "-q", "--qf", "%{VERSION}", "leafgit"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise UpdateError("LeafGit is not installed from its RPM.")
    return proc.stdout.strip()


def install() -> str:
    current = installed_version()
    version, url, digest = newest_package()
    if version_tuple(version) <= version_tuple(current):
        raise UpdateError(f"{current} is already the newest version.")
    data = fetch(url)
    if hashlib.sha256(data).hexdigest() != digest:
        raise UpdateError("The download does not match its checksum.")
    with tempfile.TemporaryDirectory(prefix="leafgit-update-") as folder:
        package = Path(folder) / f"leafgit-{version}.noarch.rpm"
        package.write_bytes(data)
        query = [RPM, "-qp", "--qf", "%{NAME} %{VERSION} %{ARCH}", str(package)]
        proc = subprocess.run(query, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or proc.stdout.strip() != f"leafgit {version} noarch":
            raise UpdateError("The file is not the LeafGit package of this release.")
        proc = subprocess.run(
            [DNF, "install", "-y", str(package)], capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            raise UpdateError(f"dnf failed: {proc.stderr.strip()[-500:]}")
    return version


def main(argv: list[str]) -> int:
    try:
        if len(argv) > 1:
            raise UpdateError("This program takes no arguments.")
        if os.geteuid() != 0:
            raise UpdateError("Run it through `leafgit update`.")
        print(install())
    except (UpdateError, OSError, ValueError, AttributeError, TypeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
