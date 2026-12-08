"""Unit and integration tests for leafgit.host_bridge and `lgit auth import-browser`."""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from leafgit.auth_manager import AuthManager
from leafgit.cli import app as cli_app
from leafgit.host_bridge import LOGIN_TIMEOUT, HostBridge, HostBridgeError

runner = CliRunner()


def _make_ready(bridge: HostBridge) -> None:
    bridge.root.mkdir(parents=True, exist_ok=True)
    (bridge.root / "ready").write_text("ok\n", encoding="utf-8")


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


def test_available_and_default_config_dir(config_dir: Path) -> None:
    bridge = HostBridge()
    assert bridge.config_dir == config_dir
    assert bridge.available is False

    # A directory named "ready" does not count as a ready marker file.
    (bridge.root / "ready").mkdir(parents=True)
    assert bridge.available is False
    (bridge.root / "ready").rmdir()

    _make_ready(bridge)
    assert bridge.available is True


def test_status_idle_stored_stale_and_corrupt(config_dir: Path) -> None:
    bridge = HostBridge(config_dir)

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
    status_file = bridge.root / "status" / "open-project.json"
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
        (bridge.root / "status" / "login-github.json").write_text(
            json.dumps(stale_payload), encoding="utf-8"
        )
        assert bridge.status("login-github") == {
            "state": "error",
            "message": "The host did not answer in time.",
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
    (bridge.root / "status" / "login-overleaf.json").write_text(
        json.dumps(old_ok), encoding="utf-8"
    )
    assert bridge.status("login-overleaf")["state"] == "success"

    # Corrupt / wrong-type JSON files fall back to idle.
    bad_file = bridge.root / "status" / "login-notebooklm.json"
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
    bridge = HostBridge(config_dir)
    status_file = bridge.root / "status" / "login-overleaf.json"
    status_file.parent.mkdir(parents=True, exist_ok=True)
    status_file.write_text(json.dumps({"updated": time.time(), "extra": "x"}), encoding="utf-8")

    assert bridge.status("login-overleaf") == {
        "state": "idle",
        "message": "",
        "user_code": None,
        "name": None,
        "path": None,
    }


def test_request_written_atomically_with_documented_fields(
    config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bridge = HostBridge(config_dir)
    _make_ready(bridge)

    replace_calls: list[tuple[Path, Path]] = []
    real_replace = os.replace

    def spy_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        replace_calls.append((Path(src), Path(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy_replace)

    bridge.open_project("/work/paper", "paper1", "ol_123")

    req_files = list((bridge.root / "requests").glob("*.json"))
    assert len(req_files) == 1
    req_file = req_files[0]
    assert stat.S_IMODE(req_file.stat().st_mode) == 0o600
    assert json.loads(req_file.read_text(encoding="utf-8")) == {
        "kind": "open",
        "path": "/work/paper",
        "name": "paper1",
        "overleaf_id": "ol_123",
    }

    # Verify the request was staged outside bridge/requests and moved in via os.replace.
    request_replaces = [(s, d) for s, d in replace_calls if d == req_file]
    assert len(request_replaces) == 1
    src_path, dst_path = request_replaces[0]
    assert src_path.parent == bridge.root
    assert dst_path.parent == bridge.root / "requests"
    assert not src_path.exists()

    # Non-GitHub browser login writes exact login request fields.
    bridge.start_login("overleaf")
    login_reqs = [
        json.loads(p.read_text(encoding="utf-8")) for p in (bridge.root / "requests").glob("*.json")
    ]
    assert {"kind": "login", "provider": "overleaf"} in login_reqs
    assert bridge.status("login-overleaf")["state"] == "pending"


def test_errors_when_bridge_absent_or_action_busy(config_dir: Path) -> None:
    bridge = HostBridge(config_dir)

    with pytest.raises(HostBridgeError, match="host helper is not running"):
        bridge.open_project(None, None, None)
    with pytest.raises(HostBridgeError, match="host helper is not running"):
        bridge.start_login("overleaf")
    assert not (bridge.root / "requests").exists()

    _make_ready(bridge)
    bridge.open_project(None, None, None)
    with pytest.raises(HostBridgeError, match="already in progress"):
        bridge.open_project("/another", "p2", None)

    bridge.set_status("login-overleaf", "waiting", "In browser")
    with pytest.raises(HostBridgeError, match="already in progress"):
        bridge.start_login("overleaf")

    # Once a busy state becomes stale, starting again is allowed.
    stale_status = {
        "state": "pending",
        "message": "Old",
        "updated": time.time() - LOGIN_TIMEOUT - 5,
    }
    (bridge.root / "status" / "login-overleaf.json").write_text(
        json.dumps(stale_status), encoding="utf-8"
    )
    bridge.start_login("overleaf")
    assert bridge.status("login-overleaf")["state"] == "pending"


def test_github_device_flow_success_and_isolation(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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

    bridge = HostBridge(config_dir)
    _make_ready(bridge)
    bridge.start_login("github")

    # Wait until the device code is published in status.
    _wait_until(lambda: bridge.status("login-github")["state"] == "waiting")
    waiting = bridge.status("login-github")
    assert waiting["user_code"] == "ABCD-1234"
    req_files = list((bridge.root / "requests").glob("*.json"))
    assert len(req_files) == 1
    assert json.loads(req_files[0].read_text(encoding="utf-8")) == {
        "kind": "login",
        "provider": "github",
    }

    # Let fake gh finish (printing a second code line that must NOT send another request).
    gate_path.write_text("go", encoding="utf-8")
    _wait_until(lambda: bridge.status("login-github")["state"] == "success")

    done = bridge.status("login-github")
    assert done["message"] == "Signed in as octocat."
    assert done["user_code"] is None

    # Host request was sent exactly once.
    assert len(list((bridge.root / "requests").glob("*.json"))) == 1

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


def test_github_login_works_without_host_helper_and_announces_code(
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

    bridge = HostBridge(config_dir)
    assert bridge.available is False

    announced: list[str] = []
    user = bridge.github_login(announce=announced.append)
    assert user == "solo_user"
    assert announced == ["Type this code at https://github.com/login/device : FACE-5678"]
    assert bridge.status("login-github")["state"] == "success"
    assert not (bridge.root / "requests").exists()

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

    # Async start_login("github") also works without the host helper ready marker.
    bridge.start_login("github")
    _wait_until(lambda: bridge.status("login-github")["state"] == "success")
    assert not (bridge.root / "requests").exists()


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
    bridge = HostBridge(config_dir)
    _make_ready(bridge)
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
    with pytest.raises(HostBridgeError, match="gh auth setup-git"):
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
record = {{"argv": sys.argv[1:], "home": str(home)}}
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps(record) + "\\n")
if mode == "fail":
    print("401 Unauthorized", file=sys.stderr)
    sys.exit(1)
(home / ".overleaf_session").write_text(sys.argv[-1], encoding="utf-8")
print(json.dumps({{"ok": True}}))
""",
    )

    bridge = HostBridge(config_dir)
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
    with pytest.raises(HostBridgeError, match="Not signed in to overleaf yet."):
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
    assert ok_calls[0]["argv"] == [
        "login",
        "--cookie",
        "overleaf_session2=s%3Avalid_cookie_12345",
    ]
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

    bridge = HostBridge(config_dir)
    cookies_payload = [{"name": "SID", "value": "nlm_cookie_val"}]
    cookies_json = json.dumps(cookies_payload)

    # 1. Failing trial check must NOT touch the real NotebookLM session.
    real_store = real_home / ".nlm_real_storage.json"
    real_store.write_text("existing-nlm-session", encoding="utf-8")
    mode_file.write_text("fail_check", encoding="utf-8")
    with pytest.raises(HostBridgeError, match="Not signed in to notebooklm yet."):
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
    bridge = HostBridge(config_dir)

    with pytest.raises(HostBridgeError, match="Bad sign-in data"):
        bridge.import_cookies("overleaf", "{not-json")

    with pytest.raises(HostBridgeError, match="expected a list"):
        bridge.import_cookies("overleaf", json.dumps({"name": "overleaf_session2", "value": "x"}))

    with pytest.raises(HostBridgeError, match="Bad sign-in data"):
        bridge.import_cookies("overleaf", json.dumps(["not-a-dict"]))

    with pytest.raises(HostBridgeError, match="overleaf_session2"):
        bridge.import_cookies("overleaf", json.dumps([{"name": "other", "value": "x"}]))

    with pytest.raises(HostBridgeError, match="unknown service 'gitlab'"):
        bridge.import_cookies("gitlab", json.dumps([]))


def test_cli_auth_import_browser_success_and_failure(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    _isolate_home_and_path(tmp_path, monkeypatch, bin_dir)
    _write_executable(
        bin_dir,
        "overleaf",
        'import json\nprint(json.dumps({"ok": True}))\n',
    )

    good = json.dumps([{"name": "overleaf_session2", "value": "s%3Acli_cookie_12345"}])
    res_ok = runner.invoke(cli_app, ["auth", "import-browser", "overleaf"], input=good)
    assert res_ok.exit_code == 0
    assert "Signed in to overleaf." in res_ok.stdout
    assert HostBridge(config_dir).status("login-overleaf")["state"] == "success"

    res_bad = runner.invoke(cli_app, ["auth", "import-browser", "overleaf"], input="{bad-json")
    assert res_bad.exit_code == 1
    assert "Bad sign-in data" in res_bad.output
