"""Ask the host (the /usr/bin/leafgit wrapper) for what a container cannot do itself.

Requests are files in ``<config>/bridge/requests``, which a systemd user unit on the host
watches. They only name a fixed action; the host decides what to run and checks every path.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from leafgit.auth_manager import AuthManager
from leafgit.fsutil import atomic_write_text
from leafgit.overleaf_wrapper import OverleafClient, OverleafError
from leafgit.registry import get_default_config_dir

LOGIN_TIMEOUT = 360  # seconds; the host gives up after 300
UPDATE_TIMEOUT = 3600  # the image of a release is several GB
_BUSY_STATES = ("pending", "waiting")
DEVICE_URL = "https://github.com/login/device"
_GH_CODE = re.compile(r"\b([0-9A-Z]{4}-[0-9A-Z]{4})\b")


class HostBridgeError(Exception):
    """Raised when the host cannot be asked, or a sign-in did not work."""


class HostBridge:
    """File-based requests to the host and their status."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = config_dir or get_default_config_dir()
        self.root = self.config_dir / "bridge"

    @property
    def available(self) -> bool:
        return (self.root / "ready").is_file()

    def status(self, key: str) -> dict[str, Any]:
        """Current state of an action; one that stays unanswered becomes an error."""
        state: dict[str, Any] = {"state": "idle", "message": ""}
        try:
            data = json.loads((self.root / "status" / f"{key}.json").read_text(encoding="utf-8"))
            updated = float(data["updated"])
            timeout = UPDATE_TIMEOUT if key == "update" else LOGIN_TIMEOUT
            if data["state"] in _BUSY_STATES and time.time() - updated > timeout:
                state = {"state": "error", "message": "The host did not answer in time."}
            else:
                state = {"message": "", **{k: v for k, v in data.items() if k != "updated"}}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        return {"user_code": None, "name": None, "path": None, **state}

    def set_status(self, key: str, state: str, message: str = "", **extra: Any) -> None:
        data = {"state": state, "message": message, "updated": time.time(), **extra}
        atomic_write_text(self.root / "status" / f"{key}.json", json.dumps(data), mode=0o600)

    def _request(self, **data: Any) -> None:
        requests = self.root / "requests"
        requests.mkdir(parents=True, exist_ok=True)
        # Written outside the watched folder, so the host never sees half a request.
        name = f"{uuid.uuid4().hex}.json"
        atomic_write_text(self.root / name, json.dumps(data), mode=0o600)
        os.replace(self.root / name, requests / name)

    def _begin(self, key: str, needs_host: bool = True) -> None:
        if needs_host and not self.available:
            raise HostBridgeError("The LeafGit host helper is not running. Run `leafgit up`.")
        if self.status(key)["state"] in _BUSY_STATES:
            raise HostBridgeError("This is already in progress.")
        self.set_status(key, "pending", "Waiting for the host...")

    def open_project(self, path: str | None, name: str | None, overleaf_id: str | None) -> None:
        """Have the host mount a project; without a path it shows a folder picker."""
        self._begin("open-project")
        self._request(kind="open", path=path, name=name, overleaf_id=overleaf_id)

    def request_update_check(self) -> None:
        """Have the host ask GitHub for the newest release."""
        if not self.available:
            raise HostBridgeError("Updates are only managed for the RPM install.")
        self._request(kind="update-check")

    def request_update(self) -> None:
        """Have the host install the newest release; it asks for a password there."""
        self._begin("update")
        self._request(kind="update")

    def start_login(self, provider: str) -> None:
        """Have the host open Firefox to sign in to a service."""
        # GitHub needs the host only to open the browser; any browser can take the code.
        self._begin(f"login-{provider}", needs_host=provider != "github")
        if provider == "github":
            threading.Thread(target=self._github_login, daemon=True).start()
        else:
            self._request(kind="login", provider=provider)

    # GitHub: `gh auth login` with its device flow; gh keeps the session itself.
    def _github_login(self) -> None:
        with contextlib.suppress(HostBridgeError):  # the status already says what happened
            self.github_login()

    def github_login(self, announce: Callable[[str], None] | None = None) -> str:
        """Sign in with `gh auth login`, reporting the one-time code; return the user name."""
        try:
            with tempfile.TemporaryDirectory() as tmp:
                self._device_flow(Path(tmp) / "gitconfig", announce)
            user = AuthManager(config_dir=self.config_dir).adopt_gh_login()
        except (HostBridgeError, OSError, ValueError, subprocess.SubprocessError) as exc:
            self.set_status("login-github", "error", str(exc))
            raise HostBridgeError(str(exc)) from exc
        self.set_status("login-github", "success", f"Signed in as {user}.")
        return user

    def _device_flow(self, spare_gitconfig: Path, announce: Callable[[str], None] | None) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
        # gh may edit the global Git config while signing in; setup-git does that properly after.
        env["GIT_CONFIG_GLOBAL"] = str(spare_gitconfig)
        login = ["gh", "auth", "login", "--hostname", "github.com", "--git-protocol", "https"]
        proc = subprocess.Popen(
            [*login, "--web", "--skip-ssh-key", "--insecure-storage"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        timer = threading.Timer(LOGIN_TIMEOUT, proc.kill)
        timer.start()
        output = []
        try:
            assert proc.stdout is not None
            asked = False
            for line in proc.stdout:
                output.append(line.strip())
                found = _GH_CODE.search(line)
                if found and not asked:
                    asked = True
                    message = f"Type this code at {DEVICE_URL}"
                    self.set_status("login-github", "waiting", message, user_code=found[1])
                    if announce:
                        announce(f"{message} : {found[1]}")
                    if self.available:
                        self._request(kind="login", provider="github")
            failed = proc.wait() != 0
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
        if failed:
            raise HostBridgeError((output or ["GitHub sign-in failed."])[-1])

    # Overleaf and NotebookLM: the host passes the cookies of its Firefox profile.
    def import_cookies(self, provider: str, raw: str) -> None:
        """Save a browser session once it is known to work, so a bad one replaces nothing."""
        try:
            cookies = json.loads(raw)
            if not isinstance(cookies, list):
                raise ValueError("expected a list")
            if provider == "overleaf":
                self._import_overleaf(cookies)
            elif provider == "notebooklm":
                self._import_notebooklm(json.dumps(cookies))
            else:
                raise ValueError(f"unknown service '{provider}'")
        except (ValueError, KeyError, TypeError) as exc:
            raise HostBridgeError(f"Bad sign-in data: {exc}") from exc
        except (OverleafError, OSError, subprocess.SubprocessError) as exc:
            raise HostBridgeError(f"Not signed in to {provider} yet.") from exc
        self.set_status(f"login-{provider}", "success", "Signed in.")

    def _import_overleaf(self, cookies: list[dict[str, Any]]) -> None:
        values = {c["name"]: c["value"] for c in cookies}
        cookie = f"overleaf_session2={values['overleaf_session2']}"
        # overleaf-cli saves the cookie before testing it, so test it in a throwaway home.
        with tempfile.TemporaryDirectory() as home:
            OverleafClient(home=Path(home)).login_cookie(cookie)
        AuthManager(config_dir=self.config_dir).save_overleaf_auth(cookie)

    def _import_notebooklm(self, cookies: str) -> None:
        def run(*args: str) -> None:
            cmd = ["notebooklm", *args]
            subprocess.run(
                cmd, input=cookies, text=True, capture_output=True, timeout=60, check=True
            )

        with tempfile.TemporaryDirectory() as tmp:
            trial = ["--storage", str(Path(tmp) / "storage_state.json")]
            run(*trial, "auth", "import-cookies", "-")
            run(*trial, "auth", "check", "--test", "--passive")
        run("auth", "import-cookies", "-")
