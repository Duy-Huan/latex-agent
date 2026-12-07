"""100%-coverage tests for Pillar 2: Unified GitHub & Overleaf AuthManager, CLI & REST API."""

from __future__ import annotations

import json
import subprocess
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


def test_mask_secret_variants() -> None:
    assert _mask_secret(None) is None
    assert _mask_secret("short") == "****"
    assert _mask_secret("ghp_1234567890abcd") == "ghp_****abcd"


def test_auth_manager_full_lifecycle(tmp_path: Path, monkeypatch: Any) -> None:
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
    assert st0["overleaf"]["connected"] is False

    # Empty secret validation
    with pytest.raises(ValueError):
        mgr.save_github_auth("   ")
    with pytest.raises(ValueError):
        mgr.save_overleaf_auth("   ")

    # Save GitHub PAT + verify 0600 permissions + clear
    gh = mgr.save_github_auth("ghp_abcdefgh123456", username="duyhuan", email="huan@example.com")
    assert gh["connected"] is True
    assert gh["username"] == "duyhuan"
    assert gh["token_masked"] == "ghp_****3456"
    assert (home_dir / ".git-credentials").is_file()
    assert (mgr.creds_path.stat().st_mode & 0o777) == 0o600

    # Save Overleaf cookie (mock OverleafClient.login)
    monkeypatch.setattr(OverleafClient, "login_cookie", lambda self, cookie: {"ok": True})
    ol = mgr.save_overleaf_auth("overleaf_session2=abcdef123456")
    assert ol["connected"] is True
    assert ol["cookie_masked"] is not None

    # Verify connections: success & failure paths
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
    assert ok_res["github"]["ok"] is True
    assert ok_res["overleaf"]["ok"] is True

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("network down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    monkeypatch.setattr(OverleafClient, "list_projects", _boom)
    fail_res = mgr.verify_connections()
    assert fail_res["github"]["ok"] is False
    assert fail_res["overleaf"]["ok"] is False

    # Clear GitHub & Overleaf + gh CLI detection fallback
    mgr.clear_github_auth()
    mgr.clear_overleaf_auth()
    monkeypatch.setattr(mgr, "_detect_gh_cli_user", lambda: "gh_cli_user")
    st_cli = mgr.get_status()
    assert st_cli["github"]["source"] == "gh_cli"
    ver_cli = mgr.verify_connections()
    assert ver_cli["github"]["ok"] is True

    # Test real _detect_gh_cli_user branches (success + FileNotFoundError)
    mgr2 = AuthManager(config_dir=cfg_dir, home_dir=home_dir)

    class _OkSub:
        returncode = 0
        stdout = "octocat\n"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _OkSub())
    assert mgr2._detect_gh_cli_user() == "octocat"

    def _no_gh(*a: Any, **k: Any) -> Any:
        raise FileNotFoundError("gh")

    monkeypatch.setattr(subprocess, "run", _no_gh)
    assert mgr2._detect_gh_cli_user() is None
    assert mgr2.verify_github()["ok"] is False

    class _FailSub:
        returncode = 1
        stdout = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _FailSub())
    assert mgr2._detect_gh_cli_user() is None


def test_auth_web_api_and_cli(tmp_path: Path, monkeypatch: Any) -> None:
    cfg_dir = tmp_path / "cfg"
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("LEAFGIT_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setattr(OverleafClient, "login_cookie", lambda self, cookie: {"ok": True})
    monkeypatch.setattr(OverleafClient, "list_projects", lambda self: [])

    client = TestClient(create_app(config_dir=cfg_dir))
    assert client.get("/api/auth/status").status_code == 200
    assert client.post("/api/auth/github", json={"token": ""}).status_code == 400
    assert (
        client.post(
            "/api/auth/github", json={"token": "ghp_1234567890", "username": "u1"}
        ).status_code
        == 200
    )
    assert client.post("/api/auth/overleaf", json={"cookie": ""}).status_code == 400
    assert client.post("/api/auth/overleaf", json={"cookie": "s%3A1234567890"}).status_code == 200
    assert client.post("/api/auth/test").status_code == 200
    assert client.delete("/api/auth/github").status_code == 200

    # CLI lgit auth github / overleaf / status
    assert (
        runner.invoke(
            cli_app, ["auth", "github", "--token", "ghp_cli12345678", "--user", "u"]
        ).exit_code
        == 0
    )
    assert (
        runner.invoke(cli_app, ["auth", "overleaf", "--cookie", "s%3Acli12345678"]).exit_code == 0
    )
    st_cli = runner.invoke(cli_app, ["auth", "status"])
    assert st_cli.exit_code == 0
    assert "GitHub:" in st_cli.stdout
