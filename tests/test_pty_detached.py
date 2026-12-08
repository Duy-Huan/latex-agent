"""A job in a web terminal goes on while no browser is attached."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from leafgit.web import pty_manager
from leafgit.web.pty_manager import PtySession


def _read_all(session: PtySession) -> bytes:
    got = bytearray()
    while chunk := session.read_chunk(65536, timeout=0.5):
        got += chunk
    return bytes(got)


def test_job_finishes_without_a_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pty_manager, "_BACKLOG", 10_000)
    session = PtySession("t", "bash", tmp_path)
    try:
        session.write("head -c 400000 /dev/zero | tr '\\0' x; echo END-OF-JOB; touch done\n")
        deadline = time.monotonic() + 15
        while not (tmp_path / "done").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert (tmp_path / "done").exists()
        time.sleep(0.3)
        backlog = _read_all(session)
        # The newest output is kept for whoever attaches next, and no more than the limit.
        assert b"END-OF-JOB" in backlog and len(backlog) <= 10_000
        assert session.read_chunk(timeout=0.01) is None
        session.write("exit\n")
        _read_all(session)
        assert session.read_chunk(timeout=0.5) == b""
    finally:
        session.terminate()
