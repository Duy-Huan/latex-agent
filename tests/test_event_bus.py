"""TDD tests for leafgit.event_bus."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from leafgit.event_bus import EventBus, FileLock, SyncEvent


def test_file_lock_acquires_and_releases(tmp_path: Path) -> None:
    lock_path = tmp_path / "sub" / "sync.lock"
    with FileLock(lock_path):
        assert lock_path.exists()


@pytest.mark.asyncio
async def test_event_bus_publish_subscribe_and_history(config_dir: Path) -> None:
    bus = EventBus(config_dir=config_dir)
    q = bus.subscribe()

    ev = SyncEvent(event_type="compile_finished", project="paper1", message="Compiled OK")
    bus.publish_sync(ev)

    received = await asyncio.wait_for(q.get(), timeout=1.0)
    assert received.event_type == "compile_finished"
    assert received.project == "paper1"

    # History persisted to JSONL
    history = bus.recent_events(limit=10)
    assert len(history) == 1
    assert history[0].message == "Compiled OK"

    # Async publish also works
    ev2 = SyncEvent(event_type="overleaf_pull", project="paper1", message="Pulled")
    await bus.publish(ev2)
    received2 = await asyncio.wait_for(q.get(), timeout=1.0)
    assert received2.event_type == "overleaf_pull"

    bus.unsubscribe(q)
    # Unsubscribing again is safe (no-op)
    bus.unsubscribe(q)


def test_event_bus_recent_events_empty_and_corrupt_lines(config_dir: Path) -> None:
    bus = EventBus(config_dir=config_dir)
    assert bus.recent_events() == []

    bus.event_log_path.write_text("not-json\n\n", encoding="utf-8")
    assert bus.recent_events() == []


def test_event_bus_default_config_dir(config_dir: Path) -> None:
    bus = EventBus()
    assert bus.config_dir == config_dir
