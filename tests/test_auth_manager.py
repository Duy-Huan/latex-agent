"""Tests for unified GitHub (`gh`) & Overleaf AuthManager, CLI & REST API."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from leafgit.auth_manager import AuthManager, _mask_secret
from leafgit.cli import app as cli_app
from leafgit.overleaf_wrapper import OverleafClient
from leafgit.web.app import create_app

runner = CliRunner()


def _write_fake_gh(bin_dir: Path, body: str) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = bin_dir / "gh"
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    script.chmod(0o755)
    return script


def _git_global_get(home_dir: Path, key: str) -> str:
    env = {**os.environ, "HOME": str(home_dir)}
    proc = subprocess.run(
        ["git", "config", "--global", "--get", key],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return proc.stdout.strip()


def _git_global_set(home_dir: Path, key: str, value: str) -> None:
    env = {**os.environ, "HOME": str(home_dir)}
    subprocess.run(
        ["git", "config", "--global", "--", key, value],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )


def test_mask_secret_variants() -> None:
    assert _mask_secret(None) is None
    assert _mask_secret("   ") is None
    assert _mask_secret("short") == "****"
    assert _mask_secret("ghp_1234567890abcd") == "ghp_****abcd"


def test_auth_manager_adopt_gh_login_and_legacy_token_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg_dir = tmp_path / "cfg"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    bin_dir = tmp_path / "bin"
    log_path = tmp_path / "gh_calls.jsonl"
    mode_file = tmp_path / "gh_mode"
    mode_file.write_text("ok_with_name", encoding="utf-8")

    _write_fake_gh(
        bin_dir,
        f"""
import json, sys
from pathlib import Path

log_path = Path({str(log_path)!r})
mode = Path({str(mode_file)!r}).read_text(encoding="utf-8").strip()
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps(args) + "\\n")

if args == ["api", "user"]:
    if mode == "bad_user":
        sys.exit(1)
    if mode == "ok_without_name":
        print(json.dumps({{"login": "octocat", "id": 42, "name": ""}}))
        sys.exit(0)
    print(json.dumps({{"login": "octocat", "id": 42, "name": "The Octocat"}}))
    sys.exit(0)
if args == ["auth", "setup-git", "--hostname", "github.com"]:
    if mode == "setup_fail":
        sys.exit(1)
    sys.exit(0)
if args == ["auth", "logout", "--hostname", "github.com"]:
    sys.exit(0)
if args[:2] == ["api", "user"] and "--jq" in args:
    if mode == "signed_out":
        sys.exit(1)
    print("octocat")
    sys.exit(0)
sys.exit(1)
""",
    )
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    mgr = AuthManager(config_dir=cfg_dir, home_dir=home_dir)
    assert not hasattr(mgr, "save_github_auth")

    # Seed legacy token + .git-credentials (with a non-GitHub entry that must be kept).
    cfg_dir.mkdir(parents=True)
    mgr.creds_path.write_text(
        json.dumps({"github": {"token": "ghp_legacy12345678", "username": "legacy_u"}}),
        encoding="utf-8",
    )
    git_creds = home_dir / ".git-credentials"
    git_creds.write_text(
        "https://legacy_u:ghp_legacy12345678@github.com\nhttps://other:tok@gitlab.com\n",
        encoding="utf-8",
    )

    # Failed adopt_gh_login (api user failure) keeps legacy token intact.
    mode_file.write_text("bad_user", encoding="utf-8")
    with pytest.raises(ValueError, match="GitHub did not say who is signed in"):
        mgr.adopt_gh_login()
    assert json.loads(mgr.creds_path.read_text(encoding="utf-8"))["github"]["token"] == (
        "ghp_legacy12345678"
    )
    assert "@github.com" in git_creds.read_text(encoding="utf-8")

    # Failed adopt_gh_login (setup-git failure) also keeps legacy token intact.
    mode_file.write_text("setup_fail", encoding="utf-8")
    with pytest.raises(ValueError, match="gh auth setup-git"):
        mgr.adopt_gh_login()
    assert json.loads(mgr.creds_path.read_text(encoding="utf-8"))["github"]["token"] == (
        "ghp_legacy12345678"
    )
    assert "@github.com" in git_creds.read_text(encoding="utf-8")

    # Successful adopt_gh_login runs setup-git, fills missing user.name/email with noreply,
    # and forgets the legacy token while keeping non-GitHub credential lines.
    mode_file.write_text("ok_with_name", encoding="utf-8")
    assert mgr.adopt_gh_login() == "octocat"
    assert _git_global_get(home_dir, "user.name") == "The Octocat"
    assert _git_global_get(home_dir, "user.email") == "42+octocat@users.noreply.github.com"
    assert "github" not in json.loads(mgr.creds_path.read_text(encoding="utf-8"))
    assert (mgr.creds_path.stat().st_mode & 0o777) == 0o600
    assert git_creds.read_text(encoding="utf-8") == "https://other:tok@gitlab.com\n"
    assert (git_creds.stat().st_mode & 0o777) == 0o600

    # Existing user.name and user.email are NOT overwritten on a subsequent adopt_gh_login.
    _git_global_set(home_dir, "user.name", "Custom Author")
    _git_global_set(home_dir, "user.email", "author@university.edu")
    mode_file.write_text("ok_without_name", encoding="utf-8")
    assert mgr.adopt_gh_login() == "octocat"
    assert _git_global_get(home_dir, "user.name") == "Custom Author"
    assert _git_global_get(home_dir, "user.email") == "author@university.edu"

    # When profile has no display name, user.name falls back to login.
    home_dir2 = tmp_path / "home2"
    home_dir2.mkdir()
    mgr2 = AuthManager(config_dir=cfg_dir, home_dir=home_dir2)
    assert mgr2.adopt_gh_login() == "octocat"
    assert _git_global_get(home_dir2, "user.name") == "octocat"
    assert _git_global_get(home_dir2, "user.email") == "42+octocat@users.noreply.github.com"

    # clear_github_auth runs `gh auth logout --hostname github.com` and forgets any token.
    res = mgr.clear_github_auth()
    assert res == {"connected": False}
    logged_calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines()]
    assert ["auth", "setup-git", "--hostname", "github.com"] in logged_calls
    assert ["auth", "logout", "--hostname", "github.com"] in logged_calls


def test_auth_manager_full_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_dir = tmp_path / "cfg"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    mgr = AuthManager(config_dir=cfg_dir, home_dir=home_dir)

    # Corrupt credentials.json recovery
    cfg_dir.mkdir(parents=True)
    mgr.creds_path.write_text("{corrupt", encoding="utf-8")
    monkeypatch.setattr(mgr, "_detect_gh_cli_user", lambda: None)
    st0 = mgr.get_status()
    assert st0["github"]["connected"] is False
    assert st0["github"]["source"] == "none"
    assert st0["overleaf"]["connected"] is False

    # Empty Overleaf secret validation
    with pytest.raises(ValueError):
        mgr.save_overleaf_auth("   ")

    # Legacy GitHub PAT saved by an older version still works for status & verify
    mgr.creds_path.write_text(
        json.dumps({"github": {"token": "ghp_abcdefgh123456", "username": "duyhuan"}}),
        encoding="utf-8",
    )
    (home_dir / ".git-credentials").write_text(
        "https://duyhuan:ghp_abcdefgh123456@github.com\n", encoding="utf-8"
    )
    st_pat = mgr.get_status()
    assert st_pat["github"]["connected"] is True
    assert st_pat["github"]["source"] == "pat"
    assert st_pat["github"]["username"] == "duyhuan"

    # Save Overleaf cookie (mock OverleafClient.login_cookie)
    monkeypatch.setattr(OverleafClient, "login_cookie", lambda self, cookie: {"ok": True})
    ol = mgr.save_overleaf_auth("overleaf_session2=abcdef123456")
    assert ol["connected"] is True
    assert ol["cookie_masked"] is not None
    assert (mgr.creds_path.stat().st_mode & 0o777) == 0o600

    # Verify connections: legacy PAT success & failure paths
    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"login": "duyhuan"}).encode("utf-8")

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=5: _FakeResp())
    monkeypatch.setattr(OverleafClient, "list_projects", lambda self: [{"id": "1"}])
    ok_res = mgr.verify_connections()
    assert ok_res["github"] == {"ok": True, "source": "pat", "username": "duyhuan"}
    assert ok_res["overleaf"]["ok"] is True

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("network down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    monkeypatch.setattr(OverleafClient, "list_projects", _boom)
    fail_res = mgr.verify_connections()
    assert fail_res["github"]["ok"] is False
    assert fail_res["github"]["source"] == "pat"
    assert fail_res["overleaf"]["ok"] is False

    # Clear GitHub (empties github-only .git-credentials) & Overleaf + gh CLI detection
    mgr.clear_github_auth()
    assert (home_dir / ".git-credentials").read_text(encoding="utf-8") == ""
    mgr.clear_overleaf_auth()
    monkeypatch.setattr(mgr, "_detect_gh_cli_user", lambda: "gh_cli_user")
    st_cli = mgr.get_status()
    assert st_cli["github"]["source"] == "gh_cli"
    assert st_cli["github"]["username"] == "gh_cli_user"
    ver_cli = mgr.verify_connections()
    assert ver_cli["github"] == {"ok": True, "source": "gh_cli", "username": "gh_cli_user"}

    # Test real _gh / _detect_gh_cli_user / _git_config_value branches
    mgr2 = AuthManager(config_dir=cfg_dir, home_dir=home_dir)

    class _OkSub:
        returncode = 0
        stdout = "octocat\n"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _OkSub())
    assert mgr2._detect_gh_cli_user() == "octocat"

    def _no_bin(*a: Any, **k: Any) -> Any:
        raise FileNotFoundError("missing")

    monkeypatch.setattr(subprocess, "run", _no_bin)
    assert mgr2._detect_gh_cli_user() is None
    assert mgr2._git_config_value("user.email") == ""
    assert mgr2.verify_github() == {
        "ok": False,
        "source": "none",
        "error": "Not signed in: run `gh auth login`.",
    }

    class _FailSub:
        returncode = 1
        stdout = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _FailSub())
    assert mgr2._detect_gh_cli_user() is None


def test_auth_web_api_and_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_dir = tmp_path / "cfg"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    bin_dir = tmp_path / "bin"
    log_path = tmp_path / "gh_cli_calls.jsonl"
    mode_file = tmp_path / "gh_cli_mode"
    mode_file.write_text("ok", encoding="utf-8")

    _write_fake_gh(
        bin_dir,
        f"""
import json, sys
from pathlib import Path

log_path = Path({str(log_path)!r})
mode = Path({str(mode_file)!r}).read_text(encoding="utf-8").strip()
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps(args) + "\\n")

if args[:2] == ["auth", "login"]:
    if mode == "fail":
        print("login rejected", flush=True)
        sys.exit(1)
    print("! First copy your one-time code: CAFE-1234", flush=True)
    sys.exit(0)
if args == ["api", "user"]:
    print(json.dumps({{"login": "cli_user", "id": 99, "name": "CLI User"}}))
    sys.exit(0)
if args == ["auth", "setup-git", "--hostname", "github.com"]:
    sys.exit(0)
if args == ["auth", "logout", "--hostname", "github.com"]:
    sys.exit(0)
if args[:2] == ["api", "user"] and "--jq" in args:
    print("cli_user")
    sys.exit(0)
sys.exit(1)
""",
    )
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(OverleafClient, "login_cookie", lambda self, cookie: {"ok": True})
    monkeypatch.setattr(OverleafClient, "list_projects", lambda self: [])

    client = TestClient(create_app(config_dir=cfg_dir))
    assert client.get("/api/auth/status").status_code == 200
    # POST /api/auth/github was removed; PAT inputs are gone from the UI.
    assert client.post("/api/auth/github", json={"token": "ghp_1234567890"}).status_code == 405
    html = client.get("/").text
    assert "authGhTokenInput" not in html
    assert "saveGithubAuth" not in html

    assert client.post("/api/auth/overleaf", json={"cookie": ""}).status_code == 400
    assert client.post("/api/auth/overleaf", json={"cookie": "s%3A1234567890"}).status_code == 200
    assert client.post("/api/auth/test").status_code == 200
    assert client.delete("/api/auth/github").status_code == 200

    # CLI: `--token` was removed; `lgit auth github` uses `gh auth login`; `--logout` logs out.
    old_flag = runner.invoke(cli_app, ["auth", "github", "--token", "ghp_cli12345678"])
    assert old_flag.exit_code != 0

    login_ok = runner.invoke(cli_app, ["auth", "github"])
    assert login_ok.exit_code == 0, login_ok.output
    assert "CAFE-1234" in login_ok.stdout
    assert "Signed in to GitHub as cli_user." in login_ok.stdout
    assert _git_global_get(home_dir, "user.email") == "99+cli_user@users.noreply.github.com"

    mode_file.write_text("fail", encoding="utf-8")
    login_fail = runner.invoke(cli_app, ["auth", "github"])
    assert login_fail.exit_code == 1
    assert "login rejected" in login_fail.output

    mode_file.write_text("ok", encoding="utf-8")
    logout_res = runner.invoke(cli_app, ["auth", "github", "--logout"])
    assert logout_res.exit_code == 0, logout_res.output
    assert "Signed out of GitHub." in logout_res.stdout

    assert (
        runner.invoke(cli_app, ["auth", "overleaf", "--cookie", "s%3Acli12345678"]).exit_code == 0
    )
    st_cli = runner.invoke(cli_app, ["auth", "status"])
    assert st_cli.exit_code == 0
    assert "GitHub:" in st_cli.stdout
