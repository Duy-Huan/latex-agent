"""100% coverage tests for real-time LiveModelPool discovery (Claude, Antigravity, Codex)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from leafgit import model_pool
from leafgit.model_pool import LiveModelPool, _classify_tier, _parse_cli_models_output


def test_classify_tier_and_parse_cli_models_output() -> None:
    assert _classify_tier("claude-opus-4-6", "claude")[0] == "Deep Reasoning"
    assert _classify_tier("antigravity-flash", "agy")[0] == "Fast"
    assert _classify_tier("gpt-5-codex", "codex")[0] == "Code & LaTeX"
    assert _classify_tier("antigravity-custom", "agy")[0] == "Antigravity"
    assert _classify_tier("claude-sonnet-4-6", "claude")[0] == "Balanced"

    assert _parse_cli_models_output("", "agy", "agy_cli") == []
    plain = _parse_cli_models_output("antigravity-pro\nantigravity-fast\n", "agy", "agy_cli")
    assert [m["id"] for m in plain] == ["antigravity-pro", "antigravity-fast"]

    str_list = _parse_cli_models_output(json.dumps(["agy-1", "agy-2"]), "agy", "agy_cli")
    assert [m["id"] for m in str_list] == ["agy-1", "agy-2"]

    dict_obj = _parse_cli_models_output(
        json.dumps({"models": [{"id": "agy-v2", "display_name": "Antigravity v2"}]}),
        "agy",
        "agy_cli",
    )
    assert dict_obj[0]["label"] == "Antigravity v2"


def test_live_model_pool_offline_fallback_and_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_MODELS_URL", raising=False)
    monkeypatch.setattr(model_pool.shutil, "which", lambda _cmd: None)
    monkeypatch.setattr(model_pool.Path, "home", lambda: tmp_path)

    pool = LiveModelPool(ttl_seconds=300.0)
    first = pool.get_models(refresh=False)
    assert first["providers"]["claude"]["source"] == "offline_default"
    assert first["providers"]["agy"]["source"] == "offline_default"
    assert first["providers"]["codex"]["source"] == "offline_default"
    # Strictly Antigravity branding (never Gemini)
    agy_labels = [m["label"] for m in first["models"] if m["provider"] == "agy"]
    assert all("Antigravity" in lbl for lbl in agy_labels)
    assert all("Gemini" not in lbl for lbl in agy_labels)

    # Cached response returned identically without refresh
    second = pool.get_models(refresh=False)
    assert second is first
    # Force refresh returns fresh dict
    refreshed = pool.get_models(refresh=True)
    assert refreshed is not first


def test_live_model_pool_real_time_providers_and_error_fallbacks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-test")
    monkeypatch.setenv("ANTIGRAVITY_MODELS_URL", "https://antigravity.example/v1/models")
    monkeypatch.setenv("ANTIGRAVITY_API_KEY", "agy-tok")

    def fake_get(url: str, headers: dict[str, str], timeout: float) -> Any:
        resp = MagicMock()
        resp.status_code = 200
        if "anthropic.com" in url:
            resp.json.return_value = {
                "data": [{"id": "claude-opus-4-7", "display_name": "Claude Opus 4.7 Live"}]
            }
        elif "openai.com" in url:
            resp.json.return_value = {
                "data": [
                    {"id": "gpt-5-codex-live"},
                    {"id": "o3-pro"},
                    {"id": "whisper-1"},
                ]
            }
        else:
            resp.text = json.dumps(
                {"models": [{"id": "antigravity-ultra", "label": "Antigravity Ultra Live"}]}
            )
        return resp

    monkeypatch.setattr(model_pool.httpx, "get", fake_get)
    pool = LiveModelPool(ttl_seconds=60.0)
    live = pool.get_models(refresh=True)
    assert live["providers"]["claude"]["source"] == "anthropic_api"
    assert live["providers"]["agy"]["source"] == "antigravity_api"
    assert live["providers"]["codex"]["source"] == "openai_api"
    ids = {m["id"] for m in live["models"]}
    assert {"claude-opus-4-7", "antigravity-ultra", "gpt-5-codex-live", "o3-pro"} <= ids
    assert "whisper-1" not in ids

    # Test agy CLI discovery & ~/.config/agy/models.json fallback when API fails
    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("network down")

    monkeypatch.setattr(model_pool.httpx, "get", boom)
    monkeypatch.setattr(
        model_pool.shutil, "which", lambda cmd: "/usr/bin/agy" if cmd == "agy" else None
    )
    monkeypatch.setattr(
        model_pool.subprocess,
        "run",
        lambda *_a, **_kw: subprocess.CompletedProcess(
            ["agy", "models", "--json"],
            0,
            stdout=json.dumps([{"id": "antigravity-cli-live", "label": "Antigravity CLI Live"}]),
            stderr="",
        ),
    )
    cli_res = pool.get_models(refresh=True)
    assert cli_res["providers"]["agy"]["source"] == "agy_cli"
    assert cli_res["providers"]["claude"]["source"] == "offline_default"
    assert cli_res["providers"]["codex"]["source"] == "offline_default"

    # When agy CLI raises, fall back to ~/.config/agy/models.json
    def cli_boom(*_a: Any, **_kw: Any) -> Any:
        raise OSError("cli failed")

    monkeypatch.setattr(model_pool.subprocess, "run", cli_boom)
    monkeypatch.setattr(model_pool.Path, "home", lambda: tmp_path)
    cfg = tmp_path / ".config" / "agy" / "models.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(["antigravity-cfg-model"]), encoding="utf-8")
    cfg_res = pool.get_models(refresh=True)
    assert cfg_res["providers"]["agy"]["source"] == "agy_config"
    assert any(m["id"] == "antigravity-cfg-model" for m in cfg_res["models"])
