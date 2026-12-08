"""Live real-time Model Pool discovery for Claude, Antigravity (agy), and OpenAI Codex."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

OFFLINE_FALLBACK_MODELS: dict[str, list[dict[str, str]]] = {
    "claude": [
        {
            "id": "claude-opus-4-6",
            "label": "Claude Opus 4.6",
            "provider": "claude",
            "cli": "claude",
            "tier": "Deep Reasoning",
            "best_for": "Paper architecture, methodology proofs & complex revisions",
        },
        {
            "id": "claude-sonnet-4-6",
            "label": "Claude Sonnet 4.6",
            "provider": "claude",
            "cli": "claude",
            "tier": "Balanced",
            "best_for": "Daily LaTeX drafting, TikZ diagrams & section polishing",
        },
        {
            "id": "claude-haiku-4-5",
            "label": "Claude Haiku 4.5",
            "provider": "claude",
            "cli": "claude",
            "tier": "Fast",
            "best_for": "Quick grammar fixes, BibTeX checks & formatting",
        },
    ],
    "agy": [
        {
            "id": "antigravity-pro",
            "label": "Antigravity Pro",
            "provider": "agy",
            "cli": "agy",
            "tier": "Deep Research",
            "best_for": "Full-PDF reading, Related Work synthesis & multi-doc reasoning",
        },
        {
            "id": "antigravity-flash",
            "label": "Antigravity Flash",
            "provider": "agy",
            "cli": "agy",
            "tier": "Fast Multimodal",
            "best_for": "Rapid plot/image inspection & iterative TikZ layout",
        },
        {
            "id": "antigravity-agent",
            "label": "Antigravity Agent",
            "provider": "agy",
            "cli": "agy",
            "tier": "Agentic",
            "best_for": "Autonomous PaperOrchestra pipeline & end-to-end builds",
        },
    ],
    "codex": [
        {
            "id": "gpt-5-codex",
            "label": "GPT-5 Codex",
            "provider": "codex",
            "cli": "codex",
            "tier": "Code & LaTeX",
            "best_for": "TikZ code generation, experiment scripts & CSV/table pipelines",
        },
        {
            "id": "o3",
            "label": "OpenAI o3",
            "provider": "codex",
            "cli": "codex",
            "tier": "Math & Logic",
            "best_for": "Formal theorems, derivations & ablation verification",
        },
        {
            "id": "gpt-4.1",
            "label": "GPT-4.1",
            "provider": "codex",
            "cli": "codex",
            "tier": "Fast",
            "best_for": "Structured LaTeX refactoring & BibTeX cleanup",
        },
    ],
}


def _classify_tier(model_id: str, provider: str) -> tuple[str, str]:
    low = model_id.lower()
    if "opus" in low or "pro" in low or low.startswith("o3") or low.startswith("o4"):
        return ("Deep Reasoning", "Complex paper architecture, proofs & deep synthesis")
    if "flash" in low or "haiku" in low or "mini" in low or "lite" in low:
        return ("Fast", "Rapid multimodal edits, formatting & BibTeX checks")
    if "codex" in low:
        return ("Code & LaTeX", "TikZ code, experiment scripts & data pipelines")
    if provider == "agy":
        return ("Antigravity", "Autonomous PaperOrchestra & LaTeX authoring")
    return ("Balanced", "General scientific writing & LaTeX editing")


def _make_entry(
    model_id: str,
    label: str,
    provider: str,
    source: str,
    tier: str | None = None,
    best_for: str | None = None,
) -> dict[str, str]:
    auto_tier, auto_best = _classify_tier(model_id, provider)
    return {
        "id": model_id,
        "label": label or model_id,
        "provider": provider,
        "cli": provider,
        "tier": tier or auto_tier,
        "best_for": best_for or auto_best,
        "source": source,
    }


def _parse_cli_models_output(raw: str, provider: str, source: str) -> list[dict[str, str]]:
    """Parse JSON array/object or line-delimited model IDs emitted by a provider CLI."""
    text = raw.strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        ids = [line.strip().split()[0] for line in text.splitlines() if line.strip()]
        return [_make_entry(mid, mid, provider, source) for mid in ids[:20]]

    if isinstance(parsed, dict):
        raw_models = parsed.get("models")
        items = raw_models if raw_models is not None else parsed.get("data", [])
    else:
        items = parsed
    results: list[dict[str, str]] = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, str) and item.strip():
                results.append(_make_entry(item.strip(), item.strip(), provider, source))
            elif isinstance(item, dict) and item.get("id"):
                mid = str(item["id"])
                label = str(
                    item.get("display_name") or item.get("label") or item.get("name") or mid
                )
                raw_tier = item.get("tier")
                raw_best = item.get("best_for")
                results.append(
                    _make_entry(
                        mid,
                        label,
                        provider,
                        source,
                        tier=str(raw_tier) if raw_tier else None,
                        best_for=str(raw_best) if raw_best else None,
                    )
                )
    return results


class LiveModelPool:
    """Real-time model pool fetching live catalogs from Claude, Antigravity, and Codex."""

    def __init__(self, ttl_seconds: float = 300.0, timeout: float = 5.0) -> None:
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self._cache: dict[str, Any] | None = None
        self._cached_at: float = 0.0
        self._lock = threading.Lock()

    def _fetch_claude(self) -> tuple[list[dict[str, str]], str]:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if api_key:
            try:
                resp = httpx.get(
                    "https://api.anthropic.com/v1/models",
                    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    models = [
                        _make_entry(
                            str(m["id"]),
                            str(m.get("display_name") or m["id"]),
                            "claude",
                            "anthropic_api",
                        )
                        for m in data
                        if isinstance(m, dict) and m.get("id")
                    ]
                    if models:
                        return models, "anthropic_api"
            except Exception:
                pass
        return [
            {**m, "source": "offline_default"} for m in OFFLINE_FALLBACK_MODELS["claude"]
        ], "offline_default"

    def _fetch_antigravity(self) -> tuple[list[dict[str, str]], str]:
        endpoint = os.environ.get("ANTIGRAVITY_MODELS_URL", "").strip()
        if endpoint:
            try:
                headers: dict[str, str] = {}
                token = os.environ.get("ANTIGRAVITY_API_KEY", "").strip()
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                resp = httpx.get(endpoint, headers=headers, timeout=self.timeout)
                if resp.status_code == 200:
                    models = _parse_cli_models_output(resp.text, "agy", "antigravity_api")
                    if models:
                        return models, "antigravity_api"
            except Exception:
                pass

        agy_bin = shutil.which("agy")
        if agy_bin:
            try:
                proc = subprocess.run(
                    [agy_bin, "models", "--json"],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    check=False,
                )
                if proc.returncode == 0:
                    models = _parse_cli_models_output(proc.stdout, "agy", "agy_cli")
                    if models:
                        return models, "agy_cli"
            except Exception:
                pass

        cfg_file = Path.home() / ".config" / "agy" / "models.json"
        if cfg_file.is_file():
            try:
                raw_cfg = cfg_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                raw_cfg = ""
            models = _parse_cli_models_output(raw_cfg, "agy", "agy_config")
            if models:
                return models, "agy_config"

        return [
            {**m, "source": "offline_default"} for m in OFFLINE_FALLBACK_MODELS["agy"]
        ], "offline_default"

    def _fetch_codex(self) -> tuple[list[dict[str, str]], str]:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if api_key:
            try:
                resp = httpx.get(
                    "https://api.openai.com/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    models = []
                    for m in data:
                        mid = str(m.get("id", "")) if isinstance(m, dict) else ""
                        low = mid.lower()
                        if mid and any(k in low for k in ("codex", "gpt-5", "gpt-4.1", "o3", "o4")):
                            models.append(_make_entry(mid, mid, "codex", "openai_api"))
                    if models:
                        models.sort(key=lambda x: x["id"], reverse=True)
                        return models[:15], "openai_api"
            except Exception:
                pass
        return [
            {**m, "source": "offline_default"} for m in OFFLINE_FALLBACK_MODELS["codex"]
        ], "offline_default"

    def get_models(self, refresh: bool = False) -> dict[str, Any]:
        """Return live-discovered models across Claude, Antigravity, and Codex (with TTL cache)."""
        with self._lock:
            now_mono = time.monotonic()
            if (
                not refresh
                and self._cache is not None
                and (now_mono - self._cached_at) < self.ttl_seconds
            ):
                return self._cache

            claude_models, claude_src = self._fetch_claude()
            agy_models, agy_src = self._fetch_antigravity()
            codex_models, codex_src = self._fetch_codex()

            payload: dict[str, Any] = {
                "models": [*claude_models, *agy_models, *codex_models],
                "providers": {
                    "claude": {"source": claude_src, "count": len(claude_models)},
                    "agy": {"source": agy_src, "count": len(agy_models)},
                    "codex": {"source": codex_src, "count": len(codex_models)},
                },
                "fetched_at": datetime.now(UTC).isoformat(),
            }
            self._cache = payload
            self._cached_at = now_mono
            return payload
