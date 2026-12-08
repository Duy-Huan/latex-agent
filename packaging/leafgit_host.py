#!/usr/bin/python3
"""LeafGit on the host: installed as /usr/bin/leafgit, with lgit as a second name.

leafgit up|down|status|logs [-f]|mcp-config           manage the container
leafgit update                                        install the newest release
leafgit uninstall [--purge] [--yes]                   remove what using it left behind
lgit register [PATH] [--name N] [--overleaf-id ID]    let the container see a Git repo
lgit unregister [PATH]                                take that back
lgit ps [--json]                                      registered projects and their state
Anything else runs `lgit` inside the container (`leafgit -- status` for the paper's status).

Only the standard library is used. The container can write to ~/.config/leafgit, so nothing
read from there is trusted. The list of mounted repos is kept where the container cannot
write, its paths are checked again every time mounts are generated, and a folder named by the
container is mounted only after the user agrees on the host.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NoReturn

HOME = Path.home()
CONFIG = HOME / ".config/leafgit"
BRIDGE = CONFIG / "bridge"
DROPIN = HOME / ".config/containers/systemd/leafgit.container.d/mounts.conf"
FIREFOX_PROFILE = HOME / ".local/share/leafgit/firefox"
# Never in CONFIG: whoever can write this list decides what the container sees.
MOUNT_LIST = HOME / ".local/share/leafgit/mounts.json"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
TOOLBOX_MARKER = Path("/run/.toolboxenv")
SELINUX = Path("/sys/fs/selinux/enforce")
ROOTS = [HOME, Path("/mnt")]
INSTALLED = "/usr/bin/leafgit"
IMAGE = "ghcr.io/duy-huan/leafgit"  # tagged with the version of the installed RPM
RELEASE_API = "https://api.github.com/repos/Duy-Huan/leafgit/releases/latest"
DOWNLOADS = "https://github.com/Duy-Huan/leafgit/releases/download"
UPDATE_HELPER = "/usr/libexec/leafgit/leafgit-update-root"
SKILLS_INSTALLER = Path("/usr/share/leafgit/global-skills/install-global-skills.sh")
UPDATE_TIMER = "leafgit-update-check.timer"
CREATED_MARK = ".created-by-leafgit"
WEB_URL = "http://127.0.0.1:8080"
MCP_URL = "http://127.0.0.1:8090/mcp"
READY_TIMEOUT = 180.0
SYNC_TIMEOUT = 120.0
LOGIN_TIMEOUT = 300.0
LABELLED_FS = {"btrfs", "ext2", "ext3", "ext4", "xfs"}
LOGIN_URLS = {
    "github": "https://github.com/login/device",
    "overleaf": "https://www.overleaf.com/login",
    "notebooklm": "https://notebooklm.google.com/",
}
FIREFOX_PREFS = """\
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
"""
# Other characters mean something to systemd or to `podman -v`.
_PLAIN_PATH = re.compile(r"/[\w./+@=-]+")
_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")
_OVERLEAF_ID = re.compile(r"local_only|[A-Za-z0-9]{1,64}")


class HostError(Exception):
    """A problem to show the user."""


class SyncBusy(HostError):
    """The container must not be stopped yet."""


def run(*cmd: str, check: bool = True, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, **kwargs)
    if check and proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        raise HostError(f"{' '.join(cmd[:3])}: {detail}")
    return proc


def systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run("systemctl", "--user", *args, check=check)


def running() -> bool:
    return systemctl("is-active", "--quiet", "leafgit.service", check=False).returncode == 0


def say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# --- files shared with the container -----------------------------------------------------


def shared_dir(path: Path) -> Path:
    """Create a folder under CONFIG, refusing one the container replaced by a link."""
    CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = CONFIG
    for part in path.relative_to(CONFIG).parts:
        current /= part
        # Checked before creating: otherwise a link would make the host write elsewhere.
        if current.is_symlink() or (current.exists() and not current.is_dir()):
            raise HostError(f"{current} must not be a symbolic link or a file.")
        current.mkdir(exist_ok=True, mode=0o700)
    return path


def write_file(path: Path, text: str) -> None:
    """Replace a file (or a link in its place) without following it."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".leafgit-")
    with os.fdopen(fd, "w", encoding="utf-8") as fp:
        fp.write(text)
    os.replace(tmp, path)


def read_json(path: Path) -> Any:
    """Read a small regular file; None for anything else."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, encoding="utf-8") as fp:
            return json.loads(fp.read(65536))
    except (OSError, ValueError):
        return None


def set_status(key: str, state: str, message: str = "", **extra: Any) -> None:
    data = {"state": state, "message": message, "updated": time.time(), **extra}
    write_file(shared_dir(BRIDGE / "status") / f"{key}.json", json.dumps(data))


def get_state(key: str) -> str:
    data = read_json(BRIDGE / "status" / f"{key}.json")
    return str(data.get("state", "")) if isinstance(data, dict) else ""


# --- mounts ------------------------------------------------------------------------------


def allowed(path: Path) -> None:
    """Refuse paths that the container has no business seeing."""
    if not _PLAIN_PATH.fullmatch(str(path)):
        raise HostError(f"{path}: spaces and special characters are not supported in the path.")
    for root in (r.resolve() for r in ROOTS):
        if path != root and path.is_relative_to(root):
            if any(part.startswith(".") for part in path.relative_to(root).parts):
                raise HostError(f"{path}: hidden folders cannot be registered.")
            return
    raise HostError(f"{path}: only folders inside {' or '.join(map(str, ROOTS))} can be used.")


def labelled(path: Path) -> None:
    """SELinux keeps containers out of file systems that cannot store its labels."""
    if SELINUX.exists():
        fs = run("findmnt", "-n", "-o", "FSTYPE", "-T", str(path)).stdout.strip()
        if fs not in LABELLED_FS:
            raise HostError(f"{path} is on {fs}; use a folder on btrfs, ext4 or xfs.")


def git_folder(repo: Path) -> Path | None:
    """The shared .git folder of a worktree, or None when .git is inside the repo."""
    dot_git = repo / ".git"
    if dot_git.is_symlink():
        raise HostError(f"{dot_git} must not be a symbolic link.")
    if dot_git.is_dir():
        return None
    if not dot_git.is_file():
        raise HostError(f"{repo} is not a Git repository.")
    text = dot_git.read_text(encoding="utf-8", errors="replace").strip()
    private = (repo / text.removeprefix("gitdir:").strip()).resolve()
    common = private.parent.parent
    try:
        back = (private / "gitdir").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        back = ""
    # The container can edit this file, so accept nothing but a real worktree of a real repo.
    if not (
        text.startswith("gitdir:")
        and private.parent.name == "worktrees"
        and common.name == ".git"
        # Otherwise this file could name a worktree of any other repo.
        and back
        and (private / back).resolve() == dot_git
        and (private / "commondir").is_file()
        and (common / "HEAD").is_file()
        and (common / "objects").is_dir()
    ):
        raise HostError(f"{repo}: only normal Git repositories and worktrees are supported.")
    allowed(common.parent)
    labelled(common)
    return common


def mounts_for(repo: Path) -> list[Path]:
    """Folders the container needs for a repo; HostError when it may not have them."""
    real = repo.resolve()
    allowed(real)
    if not real.is_dir():
        raise HostError(f"{real} does not exist on the host.")
    labelled(real)
    common = git_folder(real)
    return [real, common] if common else [real]


def registered() -> list[str]:
    data = read_json(MOUNT_LIST)
    paths = data.get("mounts") if isinstance(data, dict) else None
    return [p for p in paths if isinstance(p, str)] if isinstance(paths, list) else []


def save_registered(paths: list[str]) -> None:
    MOUNT_LIST.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    write_file(MOUNT_LIST, json.dumps({"mounts": paths}, indent=2) + "\n")


def outermost(paths: set[Path]) -> list[Path]:
    """Drop folders that another one already contains."""
    return sorted(p for p in paths if not any(parent in paths for parent in p.parents))


def write_mounts() -> bool:
    """Generate the mounts of the container; True when they changed."""
    wanted: set[Path] = set()
    for path in registered():
        try:
            # Stored resolved: a link here now means the folder was swapped.
            if str(Path(path).resolve()) != path:
                raise HostError(f"{path} now leads somewhere else; register it again.")
            wanted.update(mounts_for(Path(path)))
        except (HostError, OSError, ValueError) as exc:
            say(f"Skipped: {exc}")
    lines = [f"Volume={p}:{p}:z" for p in outermost(wanted)]
    text = "\n".join(["# Generated by `lgit register`", "[Container]", *lines, ""])
    if DROPIN.is_file() and DROPIN.read_text(encoding="utf-8") == text:
        return False
    DROPIN.parent.mkdir(parents=True, exist_ok=True)
    write_file(DROPIN, text)
    return True


def visible(path: Path) -> bool:
    """Whether the container mounts this path."""
    if not DROPIN.is_file():
        return False
    for line in DROPIN.read_text(encoding="utf-8").splitlines():
        if line.startswith("Volume=") and path.is_relative_to(line[7:].split(":")[0]):
            return True
    return False


# --- container ---------------------------------------------------------------------------


@contextlib.contextmanager
def only_one() -> Iterator[None]:
    """Let one wrapper at a time change the container."""
    with (RUNTIME / "leafgit-wrapper.lock").open("w") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def no_sync() -> Iterator[None]:
    """Hold LeafGit's sync locks: stopping it halfway through a push could lose files."""
    deadline = time.monotonic() + SYNC_TIMEOUT
    held: list[int] = []
    try:
        for path in sorted(CONFIG.glob("sync-*.lock")):
            try:
                fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError:
                continue
            held.append(fd)
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise SyncBusy("A sync is still running; try again later.") from None
                    time.sleep(0.5)
        yield
    finally:
        for fd in held:
            os.close(fd)


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3):
            return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


def wait_ready() -> None:
    deadline = time.monotonic() + READY_TIMEOUT
    while not answers(WEB_URL):
        if time.monotonic() > deadline:
            raise HostError("LeafGit did not become ready; see `leafgit logs`.")
        time.sleep(0.3)


def running_version() -> str:
    """Image tag of the running container."""
    cmd = ["podman", "inspect", "leafgit", "--format", "{{.ImageName}}"]
    proc = run(*cmd, check=False)
    return proc.stdout.strip().rpartition(":")[2] if proc.returncode == 0 else ""


def outdated() -> bool:
    """Whether the container still runs another version than the installed RPM."""
    installed = installed_version()
    return bool(installed) and running() and running_version() not in ("", installed)


def start() -> None:
    """Bring the container up with the current mounts, restarting it only when needed."""
    with only_one():
        shared_dir(CONFIG)
        shared_dir(BRIDGE / "requests")
        session = HOME / ".config/overleaf-cli"
        if not session.exists():
            session.mkdir(parents=True, mode=0o700)
            (session / CREATED_MARK).touch()  # so that `uninstall --purge` may remove it
        # An upgrade by hand leaves the old container running, with unchanged mounts.
        changed = write_mounts() or outdated()
        was_running = running()
        systemctl("daemon-reload")
        if not was_running:
            systemctl("start", "leafgit.service")
        elif changed:
            with no_sync():
                systemctl("restart", "leafgit.service")
        wait_ready()
        write_file(BRIDGE / "ready", "")


def up() -> None:
    start()
    systemctl("enable", "leafgit-bridge.service")
    systemctl("enable", "--now", "leafgit-bridge.path")
    systemctl("enable", "--now", UPDATE_TIMER)
    print(f"Web UI: {WEB_URL}\nMCP:    {MCP_URL}")


def down() -> None:
    with only_one():
        systemctl("disable", "--now", "leafgit-bridge.path", check=False)
        systemctl("disable", "leafgit-bridge.service", check=False)
        systemctl("disable", "--now", UPDATE_TIMER, check=False)
        with no_sync():
            systemctl("stop", "leafgit.service")
        for path in (DROPIN, BRIDGE / "ready"):
            path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            DROPIN.parent.rmdir()
        systemctl("daemon-reload")
    print("LeafGit stopped.")


def status() -> None:
    state = systemctl("is-active", "leafgit.service", check=False).stdout.strip()
    print(f"Container: {state or 'not installed'}")
    print(f"Web UI:    {WEB_URL} ({'ok' if answers(WEB_URL) else 'no answer'})")
    print(f"MCP:       {MCP_URL} ({'ok' if answers(MCP_URL) else 'no answer'})")
    print("Projects:")
    for path in registered() or ["(none; run `lgit register` in a repo)"]:
        print(f"  {path}")


def uninstall(purge: bool, assume_yes: bool) -> None:
    """Take back what using LeafGit left on this account; paper repos are never touched."""
    if not assume_yes:
        if not sys.stdin.isatty():
            raise HostError("Run it in a terminal, or add --yes.")
        what = "the container, images and paper skills"
        if purge:
            what += ", and ALL settings and sign-ins"
        if input(f"Remove {what}? Type yes: ").strip() != "yes":
            raise HostError("Nothing was removed.")
    with only_one(), no_sync():
        for unit in ("leafgit-bridge.path", "leafgit-bridge.service", UPDATE_TIMER):
            systemctl("disable", "--now", unit, check=False)
        systemctl("stop", "leafgit.service", check=False)
        DROPIN.unlink(missing_ok=True)
        (BRIDGE / "ready").unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            DROPIN.parent.rmdir()
        systemctl("daemon-reload")
    listed = run("podman", "images", "--format", "{{.Repository}}:{{.Tag}}", IMAGE, check=False)
    for image in listed.stdout.split():
        if run("podman", "rmi", image, check=False).returncode != 0:
            say(f"Kept the image {image}: something still uses it.")
    if SKILLS_INSTALLER.is_file():
        run(str(SKILLS_INSTALLER), "--uninstall", check=False)
    if purge:
        remove = [CONFIG, MOUNT_LIST.parent]
        session = HOME / ".config/overleaf-cli"
        if (session / CREATED_MARK).is_file():
            remove.append(session)
        elif session.exists():
            say(f"Kept {session}: LeafGit did not create it.")
        for folder in remove:
            if folder.is_symlink():
                folder.unlink()
            elif folder.is_dir():
                shutil.rmtree(folder)
    else:
        say(f"Kept your settings and sign-ins in {CONFIG} (remove them with --purge).")
    print("Done. Now remove the package: sudo dnf remove leafgit")
    print("In a toolbox also: sudo rm /usr/local/bin/leafgit /usr/local/bin/lgit")


def mcp_config() -> None:
    agy = {"mcpServers": {"leafgit": {"type": "http", "url": f"{MCP_URL}?agent=agy"}}}
    print("# Claude Code")
    print(f'claude mcp add --transport http leafgit "{MCP_URL}?agent=claude"\n')
    print("# Antigravity (agy): add to mcp_config.json")
    print(json.dumps(agy, indent=2))


def forward(args: list[str], cwd: Path) -> NoReturn:
    """Run lgit in the container, in the same folder."""
    if not running():
        start()
    cmd = ["podman", "exec", "-i"]
    if sys.stdin.isatty() and sys.stdout.isatty():
        cmd.append("-t")
    if visible(cwd):
        cmd += ["-w", str(cwd)]
    elif (cwd / ".git").exists():
        say("Note: this repo is not registered, so LeafGit cannot see it. Run `lgit register`.")
    os.execvp("podman", [*cmd, "leafgit", "lgit", *args])


# --- projects ----------------------------------------------------------------------------


def top_level(path: Path) -> Path:
    real = path.resolve()
    for folder in (real, *real.parents):
        if (folder / ".git").exists():
            return folder
    raise HostError(f"{real} is not in a Git repository on the host.")


def register(
    path: Path, name: str, overleaf_id: str, expected: Path | None = None
) -> tuple[str, Path]:
    """Mount a repo and add it to LeafGit's projects."""
    repo = top_level(path)
    if expected is not None and repo != expected:
        raise HostError("The folder changed while waiting for your answer; try again.")
    name = name or re.sub(r"[^A-Za-z0-9._-]", "-", repo.name)
    if not _NAME.fullmatch(name):
        raise HostError("The project name may only have letters, digits, '.', '_' and '-'.")
    overleaf_id = overleaf_id or "local_only"  # LeafGit's mark for a project not linked yet
    if not _OVERLEAF_ID.fullmatch(overleaf_id):
        raise HostError("The Overleaf ID may only have letters and digits.")
    mounts_for(repo)
    paths = registered()
    if str(repo) not in paths:
        save_registered([*paths, str(repo)])
    start()
    add = ["project", "add", "--overleaf-id", overleaf_id, "--", name, str(repo)]
    proc = run("podman", "exec", "leafgit", "lgit", *add, check=False)
    if proc.returncode != 0 and "already exists" not in " ".join(proc.stdout.split()):
        raise HostError(proc.stdout.strip() or proc.stderr.strip())
    return name, repo


def unregister(path: Path) -> Path:
    """Stop mounting a repo; works for one that no longer exists."""
    paths = registered()
    real = path.resolve()
    target = next((p for p in (real, *real.parents) if str(p) in paths), None)
    if target is None:
        raise HostError(f"{real} is not registered.")
    save_registered([p for p in paths if p != str(target)])
    start()
    return target


# --- updates -----------------------------------------------------------------------------


def installed_version() -> str:
    """Version of the installed RPM; empty when LeafGit was not installed from one."""
    proc = run("rpm", "-q", "--qf", "%{VERSION}", "leafgit", check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def version_tuple(text: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", text):
        raise HostError(f"Unexpected version: {text!r}")
    return tuple(map(int, text.split(".")))


def latest_release() -> tuple[str, str]:
    """Version of the newest release and the page describing it."""
    with urllib.request.urlopen(RELEASE_API, timeout=20) as response:
        data = json.loads(response.read(1_000_000))
    if not isinstance(data, dict):
        raise HostError("GitHub gave an unexpected answer.")
    version = str(data.get("tag_name", "")).removeprefix("v")
    version_tuple(version)
    return version, str(data.get("html_url", ""))


def update_check() -> bool:
    """Record for the Web UI whether a newer release exists."""
    current = installed_version()
    info: dict[str, Any] = {"current": current, "latest": "", "notes": "", "available": False}
    try:
        info["latest"], info["notes"] = latest_release()
        if current:
            info["available"] = version_tuple(info["latest"]) > version_tuple(current)
    except (HostError, OSError, ValueError) as exc:
        set_status("version", "error", f"Could not ask GitHub: {exc}", **info)
        return False
    set_status("version", "success", "", **info)
    return bool(info["available"])


def install_update() -> None:
    current = installed_version()
    if not current:
        raise HostError("LeafGit was not installed from its RPM, so it cannot update itself.")
    latest, _ = latest_release()
    if version_tuple(latest) <= version_tuple(current):
        if outdated():  # installed earlier, but the container was never switched
            update_finish(running_version())
        else:
            set_status("update", "success", f"{current} is already the newest version.")
        return
    # First the large download, while the running version keeps working.
    set_status("update", "waiting", f"Downloading LeafGit {latest} (a few GB the first time)...")
    say(f"Downloading the image of {latest}...")
    run("podman", "pull", f"{IMAGE}:{latest}")
    set_status("update", "waiting", "Enter your password in the window on the host.")
    proc = run("pkexec", UPDATE_HELPER, check=False)
    if proc.returncode in (126, 127):
        raise HostError("Not authorized, so nothing was installed.")
    if proc.returncode != 0:
        raise HostError(proc.stderr.strip() or "The installation failed.")
    set_status("update", "waiting", "Restarting LeafGit...")
    # A new process, so that the new version of this program finishes the job.
    finish = run(INSTALLED, "_update-finish", current, check=False)
    if finish.returncode != 0:
        raise HostError(finish.stderr.strip() or "LeafGit did not restart.")


def update() -> None:
    """Install the newest release, telling the Web UI how it goes."""
    try:
        install_update()
    except (HostError, OSError, ValueError) as exc:
        set_status("update", "error", str(exc))
        raise HostError(str(exc)) from exc
    say("LeafGit is up to date.")


def update_finish(previous: str) -> None:
    """Switch the running container to the version that has just been installed."""
    version = installed_version()
    try:
        with only_one():
            write_mounts()
            systemctl("daemon-reload")
            with no_sync():
                systemctl("restart", "leafgit.service")
            wait_ready()
            write_file(shared_dir(BRIDGE) / "ready", "")
    except SyncBusy as exc:
        message = f"{version} is installed. A sync is still running: run `leafgit up` after it."
        raise HostError(message) from exc
    except HostError as exc:
        old = f"{DOWNLOADS}/v{previous}/leafgit-{previous}-1.noarch.rpm"
        back = f"sudo dnf downgrade {old} && leafgit up"
        message = f"{version} is installed but did not start ({exc}) To go back: {back}"
        raise HostError(message) from exc
    note = ""
    systemctl("enable", "--now", UPDATE_TIMER, check=False)
    # Refresh the paper skills only for someone who had installed them.
    wanted = (HOME / ".agents/global-skills").is_dir() and SKILLS_INSTALLER.is_file()
    if wanted and run(str(SKILLS_INSTALLER), check=False).returncode != 0:
        note = " Some paper skills were not linked; run the installer to see why."
    update_check()
    set_status("update", "success", f"Updated to {version}.{note}", version=version)


# --- requests from the container ---------------------------------------------------------


def detached(unit: str, *args: str) -> None:
    """Run this wrapper in its own unit, so that a waiting user blocks nothing else."""
    options = ["--user", "--collect", "--quiet", "--expand-environment=no", f"--unit={unit}"]
    run("systemd-run", *options, INSTALLED, *args)


def bridge() -> None:
    """Start LeafGit and handle what the container asked for."""
    start()
    for path in sorted(shared_dir(BRIDGE / "requests").iterdir()):
        data = read_json(path)
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
        if not isinstance(data, dict):
            continue
        key, args = "", []
        # Nothing but the kind is read: the container cannot choose what gets installed.
        if data.get("kind") == "update-check":
            update_check()
        elif data.get("kind") == "update":
            key, args = "update", ["_update"]
        elif data.get("kind") == "login" and data.get("provider") in LOGIN_URLS:
            key, args = f"login-{data['provider']}", ["_login", data["provider"]]
        elif data.get("kind") == "open":
            fields = [str(data.get(k) or "") for k in ("path", "name", "overleaf_id")]
            key, args = "open-project", ["_open", *fields]
        if key:
            try:
                detached(f"leafgit-{args[0][1:]}", *args)
            except (HostError, ValueError):
                set_status(key, "error", "Another window of LeafGit is still open on the host.")


def confirm_mount(path: Path) -> Path:
    """Ask on the host before mounting a folder that the container named; return its repo."""
    repo = top_level(path)
    folders = "\n".join(map(str, mounts_for(repo)))
    if not shutil.which("zenity"):
        raise HostError("zenity is not installed on the host; run `lgit register` in a terminal.")
    set_status("open-project", "waiting", "Confirm in the window on the host.")
    question = ["zenity", "--question", "--no-markup", "--default-cancel"]
    question.append("--title=Open a project in LeafGit")
    question.append(f"--text=Let LeafGit read and change these folders?\n\n{folders}")
    if run(*question, check=False).returncode != 0:
        raise HostError("Not confirmed on the host, so nothing was opened.")
    return repo


def open_project(path: str, name: str, overleaf_id: str) -> None:
    """Mount a project for the Web UI, letting the user pick its folder."""
    try:
        expected = None
        if not path:
            set_status("open-project", "waiting", "Choose the folder in the window on the host.")
            if not shutil.which("zenity"):
                raise HostError(
                    "zenity is not installed on the host; run `lgit register` in a terminal."
                )
            title = "--title=Open a project in LeafGit"
            picked = run("zenity", "--file-selection", "--directory", title, check=False)
            path = picked.stdout.strip()
            if not path:
                raise HostError("No folder was chosen.")
        elif not os.path.isabs(path):
            raise HostError("Type the full path of the folder.")
        else:
            expected = confirm_mount(Path(path))
        name, repo = register(Path(path), name, overleaf_id, expected)
        set_status("open-project", "success", f"Opened {name}.", name=name, path=str(repo))
    except (HostError, OSError, ValueError) as exc:
        set_status("open-project", "error", str(exc))


# --- sign-in with Firefox ----------------------------------------------------------------


def wants(provider: str, host: str, name: str) -> bool:
    """Whether a cookie belongs to the service being signed in to."""
    host = host.lstrip(".")
    if provider == "overleaf":
        return name == "overleaf_session2" and host in ("overleaf.com", "www.overleaf.com")
    return provider == "notebooklm" and (host == "google.com" or host.endswith(".google.com"))


def read_cookies(provider: str) -> list[dict[str, Any]]:
    """Cookies of a service from LeafGit's own Firefox profile, even while Firefox is open."""
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        for name in ("cookies.sqlite", "cookies.sqlite-wal"):
            with contextlib.suppress(OSError):
                shutil.copy(FIREFOX_PROFILE / name, tmp)
        query = "SELECT name, value, host, path, expiry, isSecure, isHttpOnly FROM moz_cookies"
        try:
            with contextlib.closing(sqlite3.connect(Path(tmp) / "cookies.sqlite")) as db:
                rows = db.execute(query + " WHERE originAttributes = ''").fetchall()
        except sqlite3.Error:  # not created yet, or copied in the middle of a write
            return []
    return [
        {
            "name": name,
            "value": value,
            "domain": host,
            "path": path,
            # newer Firefox versions store milliseconds
            "expires": expiry // 1000 if expiry > 10**11 else expiry,
            "secure": bool(secure),
            "httpOnly": bool(http_only),
        }
        for name, value, host, path, expiry, secure, http_only in rows
        if wants(provider, host, name)
    ]


def complete(provider: str, cookies: list[dict[str, Any]]) -> bool:
    """Whether there is enough to be worth testing."""
    names = {c["name"] for c in cookies}
    return bool(names) if provider == "overleaf" else {"SID", "__Secure-1PSIDTS"} <= names


def send_cookies(provider: str, cookies: list[dict[str, Any]]) -> bool:
    """Let LeafGit test the session and keep it; through stdin, so it is never on disk."""
    cmd = ["podman", "exec", "-i", "leafgit", "lgit", "auth", "import-browser", provider]
    return run(*cmd, check=False, input=json.dumps(cookies)).returncode == 0


def signed_in(provider: str, firefox: subprocess.Popen[bytes]) -> bool:
    """Wait until the user has signed in, closed Firefox or run out of time."""
    tried: list[dict[str, Any]] = []
    deadline = time.monotonic() + LOGIN_TIMEOUT
    while time.monotonic() < deadline:
        closed = firefox.poll() is not None
        if provider == "github":  # the container finishes this one by itself
            state = get_state("login-github")
            if state in ("success", "error"):
                return True
        else:
            cookies = read_cookies(provider)
            if cookies != tried and complete(provider, cookies):
                tried = cookies
                if send_cookies(provider, cookies):
                    return True
        if closed:
            # A GitHub code can also be typed in another browser, so keep that one going.
            return provider == "github"
        time.sleep(2)
    return False


def login(provider: str) -> None:
    key = f"login-{provider}"
    try:
        binary = shutil.which("firefox")
        if not binary:
            raise HostError("Firefox is not installed on the host.")
        if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            raise HostError("No desktop session on the host to open Firefox in.")
        FIREFOX_PROFILE.mkdir(parents=True, exist_ok=True, mode=0o700)
        (FIREFOX_PROFILE / "user.js").write_text(FIREFOX_PREFS, encoding="utf-8")
        if provider != "github":
            set_status(key, "waiting", "Sign in in the Firefox window that has opened.")
        profile = ["--new-instance", "--profile", str(FIREFOX_PROFILE)]
        firefox = subprocess.Popen([binary, *profile, LOGIN_URLS[provider]])
        try:
            if not signed_in(provider, firefox):
                raise HostError("Firefox was closed, or time ran out, before you signed in.")
        finally:
            firefox.terminate()
            try:
                firefox.wait(10)
            except subprocess.TimeoutExpired:
                firefox.kill()
    except (HostError, OSError) as exc:
        set_status(key, "error", str(exc))


# --- command line ------------------------------------------------------------------------


def project_args(command: str, args: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=f"lgit {command}")
    parser.add_argument("path", nargs="?", default=".", help="folder in the repo (default: here)")
    if command == "register":
        parser.add_argument("--name", default="", help="project name (default: folder name)")
        parser.add_argument("--overleaf-id", default="", help="Overleaf project ID")
    return parser.parse_args(args)


def dispatch(prog: str, args: list[str], cwd: Path) -> None:
    command, rest = (args[0], args[1:]) if args else ("", [])
    lifecycle: dict[str, Callable[[], object]] = {
        "up": up,
        "down": down,
        "status": status,
        "update": update,
        "mcp-config": mcp_config,
        "_bridge": bridge,
        "_update": update,
        "_update-check": update_check,
    }
    if command == "register":
        opts = project_args(command, rest)
        name, repo = register(cwd / opts.path, opts.name, opts.overleaf_id)
        print(f"Registered '{name}' -> {repo}")
    elif command == "unregister":
        repo = unregister(cwd / project_args(command, rest).path)
        print(f"{repo} is no longer visible to LeafGit. Its files are untouched.")
    elif command == "bootstrap" and not visible(cwd):
        # A clone made in a folder that is not mounted vanishes with the container.
        raise HostError("Clone the repo on the host, then run `lgit register` inside it.")
    elif prog == "lgit":
        forward(args, cwd)
    elif command in lifecycle and not rest:
        lifecycle[command]()
    elif command == "uninstall" and set(rest) <= {"--purge", "--yes"}:
        uninstall("--purge" in rest, "--yes" in rest)
    elif command == "logs":
        os.execvp("podman", ["podman", "logs", *rest, "leafgit"])
    elif command == "_login" and len(rest) == 1 and rest[0] in LOGIN_URLS:
        login(rest[0])
    elif command == "_update-finish" and len(rest) == 1:
        version_tuple(rest[0])
        update_finish(rest[0])
    elif command == "_open" and len(rest) == 3:
        open_project(*rest)
    elif command in ("", "-h", "--help", "help"):
        print(__doc__)
    else:
        forward(rest if command == "--" else args, cwd)


def main(argv: list[str]) -> int:
    prog, args = os.path.basename(argv[0]), argv[1:]
    cwd = Path.cwd()
    if TOOLBOX_MARKER.exists():
        # Podman and systemd are on the host, where this same program is installed.
        host = ["flatpak-spawn", "--host", "--directory=/", INSTALLED]
        os.execvp(host[0], [*host, "--from-toolbox", prog, str(cwd), *args])
    if args[:1] == ["--from-toolbox"] and len(args) >= 3:
        prog, cwd, args = args[1], Path(args[2]), args[3:]
    try:
        dispatch(prog, args, cwd)
    except HostError as exc:
        say(f"leafgit: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
