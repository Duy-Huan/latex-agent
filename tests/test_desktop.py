"""Sign-ins, the folder picker and their status (leafgit.desktop)."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from leafgit import desktop as desktop_module
from leafgit.auth_manager import AuthManager
from leafgit.desktop import LOGIN_TIMEOUT, Desktop, DesktopError
from leafgit.registry import ProjectRegistry


def _write_executable(directory: Path, name: str, body: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / name
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    script.chmod(0o755)
    return script


def _wait_until(predicate: Callable[[], bool], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition not met before timeout"
        time.sleep(0.01)


def _isolate_home_and_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bin_dir: Path) -> Path:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    # Keep system PATH after bin_dir so `git` works, while our fakes shadow gh/overleaf/notebooklm.
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    return home


def test_available_needs_a_display(config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert Desktop().config_dir == config_dir
    assert Desktop().available is False
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert Desktop().available is True


def test_age_of_a_status(config_dir: Path) -> None:
    desktop = Desktop(config_dir)
    assert desktop.age("version") == float("inf")
    desktop.set_status("version", "success")
    assert 0 <= desktop.age("version") < 60


def test_status_idle_stored_stale_and_corrupt(config_dir: Path) -> None:
    bridge = Desktop(config_dir)

    # Idle when no status file exists.
    assert bridge.status("login-overleaf") == {
        "state": "idle",
        "message": "",
        "user_code": None,
        "name": None,
        "path": None,
    }

    # Stored status preserves fields, strips "updated", and fills missing optional keys.
    bridge.set_status("open-project", "success", "Opened", name="paper1", path="/work/paper1")
    st = bridge.status("open-project")
    assert st == {
        "state": "success",
        "message": "Opened",
        "user_code": None,
        "name": "paper1",
        "path": "/work/paper1",
    }
    status_file = bridge.root / "open-project.json"
    assert stat.S_IMODE(status_file.stat().st_mode) == 0o600

    # Fresh pending / waiting stay busy.
    bridge.set_status("login-github", "waiting", "Enter code", user_code="ABCD-1234")
    fresh = bridge.status("login-github")
    assert fresh["state"] == "waiting"
    assert fresh["user_code"] == "ABCD-1234"

    # Stale pending or waiting becomes an error.
    for busy_state in ("pending", "waiting"):
        stale_payload = {
            "state": busy_state,
            "message": "Still waiting",
            "user_code": "ABCD-1234",
            "updated": time.time() - LOGIN_TIMEOUT - 10,
        }
        (bridge.root / "login-github.json").write_text(json.dumps(stale_payload), encoding="utf-8")
        assert bridge.status("login-github") == {
            "state": "error",
            "message": "It did not finish in time.",
            "user_code": None,
            "name": None,
            "path": None,
        }

    # Old non-busy state (success) does NOT turn into a timeout error.
    old_ok = {
        "state": "success",
        "message": "Done",
        "updated": time.time() - LOGIN_TIMEOUT - 60,
    }
    (bridge.root / "login-overleaf.json").write_text(json.dumps(old_ok), encoding="utf-8")
    assert bridge.status("login-overleaf")["state"] == "success"

    # Corrupt / wrong-type JSON files fall back to idle.
    bad_file = bridge.root / "login-notebooklm.json"
    for raw in (
        "{not valid json",
        "[1, 2, 3]",
        '"plain string"',
        "42",
        json.dumps({"state": "pending"}),
        json.dumps({"state": "pending", "updated": "not-a-number"}),
    ):
        bad_file.write_text(raw, encoding="utf-8")
        assert bridge.status("login-notebooklm") == {
            "state": "idle",
            "message": "",
            "user_code": None,
            "name": None,
            "path": None,
        }


def test_status_dict_missing_state_key_falls_back_to_idle(config_dir: Path) -> None:
    """A corrupt status JSON with a valid 'updated' timestamp but no 'state' must return idle."""
    bridge = Desktop(config_dir)
    status_file = bridge.root / "login-overleaf.json"
    status_file.parent.mkdir(parents=True, exist_ok=True)
    status_file.write_text(json.dumps({"updated": time.time(), "extra": "x"}), encoding="utf-8")

    assert bridge.status("login-overleaf") == {
        "state": "idle",
        "message": "",
        "user_code": None,
        "name": None,
        "path": None,
    }


def test_one_action_at_a_time(config_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    desktop = Desktop(config_dir)
    with pytest.raises(DesktopError, match="No desktop session"):
        desktop.open_project(None, None, None)
    with pytest.raises(DesktopError, match="No desktop session"):
        desktop.start_login("overleaf")

    monkeypatch.setenv("DISPLAY", ":0")
    ran: list[str] = []
    desktop.begin("open-project", lambda: ran.append("yes"))
    _wait_until(lambda: ran == ["yes"])
    with pytest.raises(DesktopError, match="already in progress"):
        desktop.open_project("/another", "p2", None)


def _status_after(desktop: Desktop, key: str) -> dict[str, object]:
    _wait_until(lambda: desktop.status(key)["state"] in ("success", "error"))
    return desktop.status(key)


def test_open_project_by_path_and_by_picker(
    config_dir: Path, sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop = Desktop(config_dir)
    desktop.open_project(str(sample_git_repo), "paper1", "ol123")
    done = _status_after(desktop, "open-project")
    assert (done["state"], done["name"]) == ("success", "paper1")
    assert ProjectRegistry(config_dir).get_project("paper1").overleaf_id == "ol123"

    desktop.open_project("relative/path", None, None)
    assert "full path" in str(_status_after(desktop, "open-project")["message"])

    bin_dir = tmp_path / "bin"
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    _write_executable(bin_dir, "zenity", f"print({str(sample_git_repo)!r})\n")
    desktop.open_project(None, None, None)
    assert _status_after(desktop, "open-project")["name"] == "paper1"  # already registered

    _write_executable(bin_dir, "zenity", "raise SystemExit(1)\n")
    desktop.open_project(None, None, None)
    assert "No folder" in str(_status_after(desktop, "open-project")["message"])

    monkeypatch.setattr(desktop_module.shutil, "which", lambda name: None)
    desktop.open_project(None, None, None)
    assert "zenity is missing" in str(_status_after(desktop, "open-project")["message"])


def test_firefox_command(monkeypatch: pytest.MonkeyPatch) -> None:
    found = {"firefox": "/usr/bin/firefox", "flatpak-spawn": "/usr/bin/flatpak-spawn"}
    monkeypatch.setattr(desktop_module.shutil, "which", found.get)
    assert desktop_module.firefox_command() == ["/usr/bin/firefox"]
    del found["firefox"]
    assert desktop_module.firefox_command()[:3] == ["flatpak-spawn", "--host", "--directory=/"]
    found.clear()
    with pytest.raises(DesktopError, match="not found"):
        desktop_module.firefox_command()


def _cookie_db(folder: Path, rows: list[tuple[str, str, str, int]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cookies.sqlite").unlink(missing_ok=True)
    db = sqlite3.connect(folder / "cookies.sqlite")
    db.execute(
        "CREATE TABLE moz_cookies (name, value, host, path, expiry, isSecure, isHttpOnly,"
        " originAttributes)"
    )
    db.executemany("INSERT INTO moz_cookies VALUES (?, ?, ?, '/', ?, 1, 1, '')", rows)
    db.commit()
    db.close()


def test_cookies_of_the_leafgit_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEAFGIT_APP_DIR", str(tmp_path / "app"))
    assert desktop_module.read_cookies("overleaf") == []  # no database yet
    _cookie_db(
        desktop_module.firefox_profile(),
        [
            ("overleaf_session2", "v", ".overleaf.com", 2_000_000_000_000),
            ("overleaf_session2", "x", "evil.example", 1),
            ("SID", "s", ".google.com", 5),
            ("__Secure-1PSIDTS", "t", "accounts.google.com", 5),
        ],
    )
    overleaf = desktop_module.read_cookies("overleaf")
    assert [(c["value"], c["expires"]) for c in overleaf] == [("v", 2_000_000_000)]
    google = desktop_module.read_cookies("notebooklm")
    assert desktop_module.complete("notebooklm", google)
    assert not desktop_module.complete("notebooklm", google[:1])
    assert desktop_module.complete("overleaf", overleaf)
    assert not desktop_module.wants("github", "github.com", "SID")


class _Firefox:
    def __init__(self, closed_after: int, stubborn: bool = False) -> None:
        self.polls = closed_after
        self.stubborn = stubborn
        self.events: list[str] = []

    def poll(self) -> int | None:
        self.polls -= 1
        return None if self.polls > 0 else 0

    def terminate(self) -> None:
        self.events.append("terminate")

    def wait(self, timeout: float) -> int:
        if self.stubborn:
            raise desktop_module.subprocess.TimeoutExpired("firefox", timeout)
        return 0

    def kill(self) -> None:
        self.events.append("kill")


@pytest.fixture
def fake_firefox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[_Firefox]:
    monkeypatch.setenv("LEAFGIT_APP_DIR", str(tmp_path / "app"))
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(desktop_module, "firefox_command", lambda: ["firefox"])
    monkeypatch.setattr(desktop_module.time, "sleep", lambda s: None)
    windows: list[_Firefox] = [_Firefox(3)]
    real_popen = desktop_module.subprocess.Popen

    def popen(command: list[str], *args: object, **kwargs: object) -> object:
        if command[0] != "firefox":
            return real_popen(command, *args, **kwargs)  # type: ignore[call-overload]
        assert command[1:3] == ["--new-instance", "--profile"]
        return windows[0]

    monkeypatch.setattr(desktop_module.subprocess, "Popen", popen)
    return windows


def test_browser_sign_in(
    config_dir: Path, fake_firefox: list[_Firefox], monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop = Desktop(config_dir)
    tries: list[str] = []

    def import_cookies(self: Desktop, provider: str, raw: str) -> None:
        tries.append(raw)
        if len(tries) == 1:
            raise DesktopError("not yet")
        self.set_status(f"login-{provider}", "success", "Signed in.")

    cookies = iter([[{"name": "overleaf_session2", "value": v}] for v in "aab"])
    monkeypatch.setattr(desktop_module, "read_cookies", lambda provider, profile: next(cookies))
    monkeypatch.setattr(Desktop, "import_cookies", import_cookies)
    fake_firefox[0] = _Firefox(9, stubborn=True)
    desktop.start_login("overleaf")
    assert _status_after(desktop, "login-overleaf")["state"] == "success"
    assert len(tries) == 2  # the same cookies are not tested twice
    _wait_until(lambda: fake_firefox[0].events == ["terminate", "kill"])


def test_browser_sign_in_given_up(
    config_dir: Path, fake_firefox: list[_Firefox], monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop = Desktop(config_dir)
    monkeypatch.setattr(desktop_module, "read_cookies", lambda provider, profile: [])
    desktop.browser_login("overleaf")
    assert "closed, or time ran out" in desktop.status("login-overleaf")["message"]
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    desktop.browser_login("overleaf")
    assert "No desktop session" in desktop.status("login-overleaf")["message"]


def test_github_device_flow_success_and_isolation(
    config_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_firefox: list[_Firefox],
) -> None:
    import subprocess

    bin_dir = tmp_path / "bin"
    home = _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)
    log_path = tmp_path / "gh_calls.jsonl"
    gate_path = tmp_path / "release_gh"
    old_token = "ghp_legacy_token_from_older_version"

    # Pre-store an old saved token (must be forgotten on success) and an existing git user.email
    # (must be preserved while missing user.name is filled).
    (config_dir / "credentials.json").write_text(
        json.dumps({"github": {"token": old_token, "username": "old_user"}}), encoding="utf-8"
    )
    (home / ".git-credentials").write_text(
        f"https://old_user:{old_token}@github.com\nhttps://keep:tok@gitlab.com\n",
        encoding="utf-8",
    )
    git_env = {**os.environ, "HOME": str(home)}
    subprocess.run(
        ["git", "config", "--global", "user.email", "researcher@example.com"],
        env=git_env,
        check=True,
        capture_output=True,
    )

    # Plant ambient tokens that must NEVER reach `gh auth login`, and clear GH_CONFIG_DIR.
    monkeypatch.setenv("GH_TOKEN", "ambient-gh-token-must-not-leak")
    monkeypatch.setenv("GITHUB_TOKEN", "ambient-github-token-must-not-leak")
    monkeypatch.delenv("GH_CONFIG_DIR", raising=False)
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)

    _write_executable(
        bin_dir,
        "gh",
        f"""
import json, os, sys, time
from pathlib import Path

log_path = Path({str(log_path)!r})
gate_path = Path({str(gate_path)!r})
record = {{
    "argv": sys.argv[1:],
    "gh_token": os.environ.get("GH_TOKEN"),
    "github_token": os.environ.get("GITHUB_TOKEN"),
    "gh_config_dir": os.environ.get("GH_CONFIG_DIR"),
    "git_config_global": os.environ.get("GIT_CONFIG_GLOBAL"),
}}
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps(record) + "\\n")

args = sys.argv[1:]
if args[:2] == ["auth", "login"]:
    print("! First copy your one-time code: ABCD-1234", flush=True)
    deadline = time.monotonic() + 10.0
    while not gate_path.exists():
        if time.monotonic() >= deadline:
            sys.exit(2)
        time.sleep(0.01)
    print("! Another code line: WXYZ-9999", flush=True)
    sys.exit(0)
if args == ["api", "user"]:
    print(json.dumps({{"login": "octocat", "id": 12345, "name": "The Octocat"}}), flush=True)
    sys.exit(0)
if args == ["auth", "setup-git", "--hostname", "github.com"]:
    sys.exit(0)
sys.exit(1)
""",
    )

    bridge = Desktop(config_dir)
    bridge.start_login("github")

    # Wait until the device code is published in status.
    _wait_until(lambda: bridge.status("login-github")["state"] == "waiting")
    waiting = bridge.status("login-github")
    assert waiting["user_code"] == "ABCD-1234"

    # Let fake gh finish (printing a second code line that must NOT open another window).
    gate_path.write_text("go", encoding="utf-8")
    _wait_until(lambda: bridge.status("login-github")["state"] == "success")

    done = bridge.status("login-github")
    assert done["message"] == "Signed in as octocat."
    assert done["user_code"] is None

    _wait_until(lambda: fake_firefox[0].events == ["terminate"])

    # Old saved token was forgotten from credentials.json and .git-credentials.
    creds = json.loads((config_dir / "credentials.json").read_text(encoding="utf-8"))
    assert "github" not in creds
    assert (home / ".git-credentials").read_text(
        encoding="utf-8"
    ) == "https://keep:tok@gitlab.com\n"

    # Existing user.email was kept; missing user.name was filled in isolated HOME/.gitconfig.
    git_name = subprocess.run(
        ["git", "config", "--global", "--get", "user.name"],
        env=git_env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_email = subprocess.run(
        ["git", "config", "--global", "--get", "user.email"],
        env=git_env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert git_name == "The Octocat"
    assert git_email == "researcher@example.com"

    # Inspect gh calls: no throwaway GH_CONFIG_DIR; throwaway GIT_CONFIG_GLOBAL during login only.
    records = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [r["argv"][:2] for r in records] == [
        ["auth", "login"],
        ["api", "user"],
        ["auth", "setup-git"],
    ]
    login_call, api_call, setup_call = records
    assert login_call["gh_token"] is None
    assert login_call["github_token"] is None
    assert login_call["gh_config_dir"] is None
    assert login_call["git_config_global"] is not None
    spare_gitconfig = Path(login_call["git_config_global"])
    assert spare_gitconfig.parent != home
    assert spare_gitconfig.parent != config_dir
    _wait_until(lambda: not spare_gitconfig.parent.exists())

    # Post-login calls keep gh's normal session and do NOT use the throwaway GIT_CONFIG_GLOBAL.
    for call in (api_call, setup_call):
        assert call["gh_config_dir"] is None
        assert call["git_config_global"] is None


def test_github_login_works_without_a_desktop_and_announces_code(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    bin_dir = tmp_path / "bin"
    home = _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)

    _write_executable(
        bin_dir,
        "gh",
        """
import json, sys

args = sys.argv[1:]
if args[:2] == ["auth", "login"]:
    print("! First copy your one-time code: FACE-5678", flush=True)
    sys.exit(0)
if args == ["api", "user"]:
    print(json.dumps({"login": "solo_user", "id": 77, "name": "Solo User"}), flush=True)
    sys.exit(0)
if args == ["auth", "setup-git", "--hostname", "github.com"]:
    sys.exit(0)
sys.exit(1)
""",
    )

    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    bridge = Desktop(config_dir)
    assert bridge.available is False

    announced: list[str] = []
    user = bridge.github_login(announce=announced.append)
    assert user == "solo_user"
    assert announced == ["Type this code at https://github.com/login/device : FACE-5678"]
    assert bridge.status("login-github")["state"] == "success"

    # Missing user.name and user.email were both populated with the GitHub noreply email.
    git_env = {**os.environ, "HOME": str(home)}
    assert (
        subprocess.run(
            ["git", "config", "--global", "--get", "user.name"],
            env=git_env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        == "Solo User"
    )
    assert (
        subprocess.run(
            ["git", "config", "--global", "--get", "user.email"],
            env=git_env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        == "77+solo_user@users.noreply.github.com"
    )

    # Async start_login("github") also works without a desktop.
    bridge.start_login("github")
    _wait_until(lambda: bridge.status("login-github")["state"] == "success")


def test_github_device_flow_failure_and_missing_gh(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    home = _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)

    # Plant a legacy saved token: every failed sign-in MUST leave it intact.
    legacy_creds = {"github": {"token": "ghp_survives_failure_123", "username": "legacy"}}
    (config_dir / "credentials.json").write_text(json.dumps(legacy_creds), encoding="utf-8")
    git_creds = home / ".git-credentials"
    git_creds.write_text("https://legacy:ghp_survives_failure_123@github.com\n", encoding="utf-8")

    def _assert_legacy_intact() -> None:
        assert json.loads((config_dir / "credentials.json").read_text(encoding="utf-8")) == (
            legacy_creds
        )
        assert "ghp_survives_failure_123@github.com" in git_creds.read_text(encoding="utf-8")

    # Non-zero exit with diagnostic output.
    _write_executable(
        bin_dir,
        "gh",
        """
import sys
print("device flow rejected", flush=True)
sys.exit(1)
""",
    )
    bridge = Desktop(config_dir)
    bridge.start_login("github")
    _wait_until(lambda: bridge.status("login-github")["state"] == "error")
    assert bridge.status("login-github")["message"] == "device flow rejected"
    _assert_legacy_intact()

    # Non-zero exit with empty output uses default error message.
    _write_executable(bin_dir, "gh", "import sys\nsys.exit(1)\n")
    bridge.start_login("github")
    _wait_until(lambda: bridge.status("login-github")["state"] == "error")
    assert bridge.status("login-github")["message"] == "GitHub sign-in failed."
    _assert_legacy_intact()

    # `gh auth login` succeeds, but `gh auth setup-git` fails: legacy token must still survive.
    _write_executable(
        bin_dir,
        "gh",
        """
import json, sys
args = sys.argv[1:]
if args[:2] == ["auth", "login"]:
    print("! First copy your one-time code: DEAD-BEEF", flush=True)
    sys.exit(0)
if args == ["api", "user"]:
    print(json.dumps({"login": "octocat", "id": 1}))
    sys.exit(0)
sys.exit(1)
""",
    )
    with pytest.raises(DesktopError, match="gh auth setup-git"):
        bridge.github_login()
    assert bridge.status("login-github")["state"] == "error"
    _assert_legacy_intact()

    # Missing gh executable sets error status and keeps legacy token.
    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    bridge.start_login("github")
    _wait_until(lambda: bridge.status("login-github")["state"] == "error")
    assert bridge.status("login-github")["message"]
    _assert_legacy_intact()


def test_import_cookies_overleaf_trial_and_save(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    real_home = _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)
    log_path = tmp_path / "overleaf_calls.jsonl"
    mode_file = tmp_path / "overleaf_mode"

    _write_executable(
        bin_dir,
        "overleaf",
        f"""
import json, os, sys
from pathlib import Path

log_path = Path({str(log_path)!r})
mode = Path({str(mode_file)!r}).read_text(encoding="utf-8").strip()
home = Path(os.environ["HOME"])
secret = sys.stdin.read()
record = {{"argv": sys.argv[1:], "stdin": secret, "home": str(home)}}
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps(record) + "\\n")
if mode == "fail":
    print("401 Unauthorized", file=sys.stderr)
    sys.exit(1)
(home / ".overleaf_session").write_text(secret, encoding="utf-8")
print(json.dumps({{"ok": True}}))
""",
    )

    bridge = Desktop(config_dir)
    cookies_json = json.dumps(
        [
            {"name": "other", "value": "ignored"},
            {"name": "overleaf_session2", "value": "s%3Avalid_cookie_12345"},
        ]
    )

    # 1. Failing trial must NOT touch the existing real session or credentials.
    (real_home / ".overleaf_session").write_text("existing-session", encoding="utf-8")
    (config_dir / "credentials.json").write_text(
        json.dumps({"overleaf": {"connected": True, "cookie_masked": "old****mask"}}),
        encoding="utf-8",
    )
    mode_file.write_text("fail", encoding="utf-8")
    with pytest.raises(DesktopError, match="Not signed in to overleaf yet."):
        bridge.import_cookies("overleaf", cookies_json)

    fail_calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(fail_calls) == 1
    assert fail_calls[0]["home"] != str(real_home)
    assert not Path(fail_calls[0]["home"]).exists()
    assert (real_home / ".overleaf_session").read_text(encoding="utf-8") == "existing-session"
    saved_before = json.loads((config_dir / "credentials.json").read_text(encoding="utf-8"))
    assert saved_before["overleaf"]["cookie_masked"] == "old****mask"
    assert bridge.status("login-overleaf")["state"] == "idle"

    # 2. Successful trial runs with a throwaway HOME first, then saves to the real HOME.
    log_path.unlink()
    mode_file.write_text("ok", encoding="utf-8")
    bridge.import_cookies("overleaf", cookies_json)

    ok_calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(ok_calls) == 2
    assert ok_calls[0]["argv"] == ["login", "--cookie", "-"]
    assert ok_calls[0]["stdin"] == "overleaf_session2=s%3Avalid_cookie_12345"
    assert ok_calls[0]["home"] != str(real_home)
    assert not Path(ok_calls[0]["home"]).exists()
    assert ok_calls[1]["argv"] == ok_calls[0]["argv"]
    assert ok_calls[1]["home"] == str(real_home)
    assert (real_home / ".overleaf_session").read_text(
        encoding="utf-8"
    ) == "overleaf_session2=s%3Avalid_cookie_12345"
    assert AuthManager(config_dir=config_dir, home_dir=real_home).get_status()["overleaf"][
        "connected"
    ]
    assert bridge.status("login-overleaf")["state"] == "success"


def test_import_cookies_notebooklm_trial_and_save(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    real_home = _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)
    log_path = tmp_path / "nlm_calls.jsonl"
    mode_file = tmp_path / "nlm_mode"

    _write_executable(
        bin_dir,
        "notebooklm",
        f"""
import json, os, sys
from pathlib import Path

log_path = Path({str(log_path)!r})
mode = Path({str(mode_file)!r}).read_text(encoding="utf-8").strip()
stdin_data = sys.stdin.read()
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps({{"argv": args, "stdin": stdin_data}}) + "\\n")

if mode == "fail_check" and "check" in args:
    sys.exit(1)
if "--storage" in args:
    idx = args.index("--storage")
    storage_file = Path(args[idx + 1])
    if "import-cookies" in args:
        storage_file.write_text(stdin_data, encoding="utf-8")
else:
    real_store = Path(os.environ["HOME"]) / ".nlm_real_storage.json"
    real_store.write_text(stdin_data, encoding="utf-8")
""",
    )

    bridge = Desktop(config_dir)
    cookies_payload = [{"name": "SID", "value": "nlm_cookie_val"}]
    cookies_json = json.dumps(cookies_payload)

    # 1. Failing trial check must NOT touch the real NotebookLM session.
    real_store = real_home / ".nlm_real_storage.json"
    real_store.write_text("existing-nlm-session", encoding="utf-8")
    mode_file.write_text("fail_check", encoding="utf-8")
    with pytest.raises(DesktopError, match="Not signed in to notebooklm yet."):
        bridge.import_cookies("notebooklm", cookies_json)

    fail_calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(fail_calls) == 2
    assert fail_calls[0]["argv"][0] == "--storage"
    assert fail_calls[1]["argv"][0] == "--storage"
    assert real_store.read_text(encoding="utf-8") == "existing-nlm-session"
    assert bridge.status("login-notebooklm")["state"] == "idle"

    # 2. Successful trial imports + checks in throwaway --storage, then imports to real storage.
    log_path.unlink()
    mode_file.write_text("ok", encoding="utf-8")
    bridge.import_cookies("notebooklm", cookies_json)

    ok_calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(ok_calls) == 3
    trial_storage = Path(ok_calls[0]["argv"][1])
    assert ok_calls[0]["argv"] == [
        "--storage",
        str(trial_storage),
        "auth",
        "import-cookies",
        "-",
    ]
    assert json.loads(ok_calls[0]["stdin"]) == cookies_payload
    assert ok_calls[1]["argv"] == [
        "--storage",
        str(trial_storage),
        "auth",
        "check",
        "--test",
        "--passive",
    ]
    assert ok_calls[2]["argv"] == ["auth", "import-cookies", "-"]
    assert json.loads(ok_calls[2]["stdin"]) == cookies_payload
    assert not trial_storage.parent.exists()
    assert json.loads(real_store.read_text(encoding="utf-8")) == cookies_payload
    assert bridge.status("login-notebooklm")["state"] == "success"


def test_import_cookies_validation_errors(config_dir: Path) -> None:
    bridge = Desktop(config_dir)

    with pytest.raises(DesktopError, match="Bad sign-in data"):
        bridge.import_cookies("overleaf", "{not-json")

    with pytest.raises(DesktopError, match="expected a list"):
        bridge.import_cookies("overleaf", json.dumps({"name": "overleaf_session2", "value": "x"}))

    with pytest.raises(DesktopError, match="Bad sign-in data"):
        bridge.import_cookies("overleaf", json.dumps(["not-a-dict"]))

    with pytest.raises(DesktopError, match="overleaf_session2"):
        bridge.import_cookies("overleaf", json.dumps([{"name": "other", "value": "x"}]))

    with pytest.raises(DesktopError, match="unknown service 'gitlab'"):
        bridge.import_cookies("gitlab", json.dumps([]))


@pytest.mark.parametrize("provider", ["overleaf", "notebooklm"])
def test_sign_in_for_a_server_keeps_nothing_here(
    config_dir: Path,
    tmp_path: Path,
    fake_firefox: list[_Firefox],
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    app = tmp_path / "app"
    left_over = app / "firefox-remote-lab.old"
    left_over.mkdir(parents=True)
    os.utime(left_over, (0, 0))
    names = ["overleaf_session2", "SID", "__Secure-1PSIDTS"]
    profiles: list[Path] = []
    sent: list[tuple[str, str, str]] = []

    def read(service: str, profile: Path) -> list[dict[str, str]]:
        assert profile.parent == app and profile.name.startswith("firefox-remote-nha.")
        assert stat.S_IMODE(profile.stat().st_mode) == 0o700
        profiles.append(profile)
        (profile / "cookies.sqlite").write_text("secret", encoding="utf-8")
        return [{"name": n, "value": f"v{len(profiles)}"} for n in names]

    def send(folder: Path, server: str, service: str, cookies: str) -> bool:
        sent.append((server, service, cookies))
        return len(sent) == 2  # the first ones are not signed in yet

    monkeypatch.setattr(desktop_module, "read_cookies", read)
    monkeypatch.setattr(desktop_module, "send_cookies", send)
    monkeypatch.setattr(
        Desktop, "import_cookies", lambda *args: pytest.fail("stored on this machine")
    )
    fake_firefox[0] = _Firefox(9)
    desktop = Desktop(config_dir)
    desktop.start_server_login(provider, "nha")
    key = f"login-{provider}-nha"
    done = _status_after(desktop, key)
    assert (done["state"], done["message"]) == ("success", "Signed in on nha.")
    assert desktop.status(f"login-{provider}")["state"] == "idle"
    assert [s[:2] for s in sent] == [("nha", provider)] * 2
    _wait_until(lambda: not profiles[0].exists())
    assert not left_over.exists() and not (app / "firefox").exists()
    assert not any("v2" in p.read_text() for p in config_dir.rglob("*") if p.is_file())


def test_sign_in_for_a_server_that_cannot_be_reached(
    config_dir: Path,
    tmp_path: Path,
    fake_firefox: list[_Firefox],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def send(*args: object) -> bool:
        raise desktop_module.RemoteError("Cannot reach me@pc over SSH: timed out")

    monkeypatch.setattr(
        desktop_module,
        "read_cookies",
        lambda *args: [{"name": "overleaf_session2", "value": "x"}],
    )
    monkeypatch.setattr(desktop_module, "send_cookies", send)
    desktop = Desktop(config_dir)
    desktop.browser_login("overleaf", "nha")
    result = desktop.status("login-overleaf-nha")
    assert result["state"] == "error" and "Cannot reach" in result["message"]
    assert list((tmp_path / "app").glob("firefox-remote-*")) == []


def test_list_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("Beta/.git", "alpha", ".hidden"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    found = desktop_module.list_folders(str(tmp_path))
    assert [(f["name"], f["git"]) for f in found["folders"]] == [("alpha", False), ("Beta", True)]
    assert found["path"] == str(tmp_path) and found["parent"] == str(tmp_path.parent)
    assert (found["git"], found["truncated"]) == (False, False)
    assert desktop_module.list_folders(str(tmp_path / "Beta"))["git"] is True
    assert desktop_module.list_folders("/")["parent"] == ""
    monkeypatch.setenv("HOME", str(tmp_path / "alpha"))
    assert desktop_module.list_folders()["path"] == str(tmp_path / "alpha")
    monkeypatch.setattr(desktop_module, "MAX_FOLDERS", 1)
    assert desktop_module.list_folders(str(tmp_path))["truncated"] is True
    for bad in ("relative", str(tmp_path / "missing"), str(tmp_path / "notes.txt"), "/a\0b"):
        with pytest.raises(DesktopError):
            desktop_module.list_folders(bad)
