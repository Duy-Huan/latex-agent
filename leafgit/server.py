"""Where LeafGit is installed, and its background Web/MCP server (no systemd: `lgit up`)."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from leafgit import __version__
from leafgit.fsutil import atomic_write_text
from leafgit.registry import get_default_config_dir

DEFAULT_PORT = 8765
READY_TIMEOUT = 60.0
STOP_TIMEOUT = 15.0
SYNC_TIMEOUT = 120.0


class ServiceError(Exception):
    """A problem to show the user."""


class SyncBusy(ServiceError):
    """Stopping now could cut a push to Overleaf in half."""


# /usr/lib/leafgit when installed from the RPM, the checkout otherwise.
ROOT = Path(__file__).resolve().parent.parent
SKILLS_INSTALLER = Path("/usr/share/leafgit/global-skills/install-global-skills.sh")


def app_dir() -> Path:
    """Per-user state: LeafGit's Firefox profile and the running server."""
    env = os.environ.get("LEAFGIT_APP_DIR")
    return Path(env) if env else Path.home() / ".local/share/leafgit"


def is_installed() -> bool:
    """Whether this process runs from the RPM (not a development checkout)."""
    return (ROOT / "lgit.py").is_file()


def setup_env() -> None:
    """Make the bundled tools findable and keep their sign-ins in LeafGit's own folder."""
    if not is_installed():
        return
    # Compiles and terminals started by LeafGit must not import its libraries.
    os.environ.pop("PYTHONPATH", None)
    paths = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p != str(ROOT / "bin")]
    os.environ["PATH"] = os.pathsep.join([str(ROOT / "bin"), *paths])
    os.environ.setdefault("NOTEBOOKLM_HOME", str(get_default_config_dir() / "notebooklm"))


def url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def answers(address: str) -> bool:
    try:
        with urllib.request.urlopen(address, timeout=2):
            return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


def listens(port: int) -> bool:
    """Whether anything, web server or not, already holds the port."""
    with socket.socket() as sock:
        sock.settimeout(2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _state_file() -> Path:
    return app_dir() / "server.json"


def log_file() -> Path:
    return app_dir() / "server.log"


def running() -> dict[str, Any] | None:
    """The server started by `up`, if its process is still that server."""
    try:
        state = json.loads(_state_file().read_text(encoding="utf-8"))
        pid, port = int(state["pid"]), int(state["port"])
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if b"leafgit.cli" not in cmdline or str(port).encode() not in cmdline:
        return None  # the number now belongs to another process
    return {"pid": pid, "port": port, "version": state.get("version")}


def up(port: int | None = None) -> int:
    """Start the server in the background (localhost only); return its port."""
    state = running()
    if state:
        if port and port != state["port"]:
            raise ServiceError(f"Already running on port {state['port']}; `lgit down` first.")
        if state["version"] == __version__:
            return int(state["port"])
        port = int(state["port"])  # an upgrade: the running one still has the old code
        down()
    port = port or DEFAULT_PORT
    if listens(port):
        hint = "an old LeafGit container? On the host: podman rm -f leafgit"
        raise ServiceError(
            f"Something else already listens on port {port} ({hint}). Or use --port."
        )
    app_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    # -P: files in the home folder must not shadow the libraries.
    command = [sys.executable, "-P", "-m", "leafgit.cli", "ui", "--host", "127.0.0.1"]
    command += ["--port", str(port)]
    env = None
    if is_installed():
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "vendor")])}
    with log_file().open("ab") as log:
        proc = subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,  # outlives the terminal that ran `lgit up`
            cwd=Path.home(),
        )
    started = {"pid": proc.pid, "port": port, "version": __version__}
    atomic_write_text(_state_file(), json.dumps(started), mode=0o600)
    deadline = time.monotonic() + READY_TIMEOUT
    while not answers(url(port)):
        if proc.poll() is not None or time.monotonic() > deadline:
            proc.kill()
            _state_file().unlink(missing_ok=True)
            raise ServiceError(f"LeafGit did not start; see {log_file()}")
        time.sleep(0.2)
    return port


@contextlib.contextmanager
def no_sync(timeout: float | None = None) -> Iterator[None]:
    """Hold every sync lock: stopping halfway through a push could lose files."""
    deadline = time.monotonic() + (SYNC_TIMEOUT if timeout is None else timeout)
    held = []
    try:
        for path in sorted(get_default_config_dir().glob("sync-*.lock")):
            fp = path.open("a+")
            held.append(fp)
            while True:
                try:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise SyncBusy("A sync is still running; try again later.") from None
                    time.sleep(0.5)
        yield
    finally:
        for fp in held:
            fp.close()


def _alive(pid: int) -> bool:
    with contextlib.suppress(ChildProcessError):
        os.waitpid(pid, os.WNOHANG)  # reap it when this process started it
    try:
        status = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return status.rpartition(")")[2].split()[0] != "Z"


def down() -> bool:
    """Stop the server; return whether one was running."""
    state = running()
    if not state:
        _state_file().unlink(missing_ok=True)
        return False
    pid = int(state["pid"])
    with no_sync():
        os.killpg(pid, signal.SIGTERM)
        deadline = time.monotonic() + STOP_TIMEOUT
        while _alive(pid):
            if time.monotonic() > deadline:
                os.killpg(pid, signal.SIGKILL)
                break
            time.sleep(0.2)
    _state_file().unlink(missing_ok=True)
    return True
