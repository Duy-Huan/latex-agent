"""Settings API: updates and this machine's name."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from leafgit import __version__
from leafgit.web.app import create_app


def test_update_without_the_rpm_is_read_only(config_dir: Path) -> None:
    client = TestClient(create_app(config_dir))
    data = client.get("/api/system/update").json()
    assert (data["version"], data["managed"]) == (__version__, False)
    for action in ("check", "apply"):
        assert client.post(f"/api/system/update/{action}").status_code == 503
    assert client.post("/api/system/update/other").status_code == 422


def test_update_requests_reach_the_host(config_dir: Path) -> None:
    bridge = config_dir / "bridge"
    bridge.mkdir(parents=True)
    (bridge / "ready").write_text("")
    client = TestClient(create_app(config_dir))
    assert client.post("/api/system/update/check").status_code == 202
    assert client.post("/api/system/update/apply").status_code == 202
    sent = sorted(json.loads(p.read_text())["kind"] for p in (bridge / "requests").iterdir())
    assert sent == ["update", "update-check"]
    assert client.post("/api/system/update/apply").status_code == 503  # already running


def test_a_slow_update_is_not_given_up_like_a_sign_in(config_dir: Path) -> None:
    status = config_dir / "bridge" / "status"
    status.mkdir(parents=True)
    old = {"state": "waiting", "message": "Downloading", "updated": time.time() - 900}
    for key in ("update", "login-overleaf"):
        (status / f"{key}.json").write_text(json.dumps(old))
    client = TestClient(create_app(config_dir))
    assert client.get("/api/system/update").json()["update"]["state"] == "waiting"
    assert client.get("/api/auth/browser-login/overleaf").json()["state"] == "error"


def test_machine_name_and_role(config_dir: Path) -> None:
    client = TestClient(create_app(config_dir))
    saved = client.post(
        "/api/system/node", json={"device_name": "laptop", "node_role": "secondary"}
    )
    assert saved.status_code == 200
    assert client.get("/api/system/node").json() == {
        "device_name": "laptop",
        "node_role": "secondary",
    }
    assert client.post("/api/system/node", json={"node_role": "boss"}).status_code == 422
