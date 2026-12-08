"""Interactive WebSocket PTY session manager supporting detach/re-attach for claude/agy/bash."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import termios
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ALLOWED_PTY_COMMANDS = {"claude", "agy", "codex", "bash", "sh", "lgit"}

_BACKLOG = 1024 * 1024  # output kept while no browser is attached

_REMOTE_URL_RE = re.compile(
    r"https://(claude\.ai/code/[^\s\x1b]+|antigravity\.google/[^\s\x1b]+"
    r"|chatgpt\.com/codex[^\s\x1b]*)"
)


class PtySession:
    """Single pseudo-terminal subprocess session."""

    def __init__(self, session_id: str, command: str, cwd: Path) -> None:
        self.session_id = session_id
        self.command = command
        self.cwd = cwd.resolve()
        self.created_at = datetime.now(UTC).isoformat()

        self.remote_url: str | None = None
        self._closed = False

        master_fd, slave_fd = pty.openpty()
        self.master_fd = master_fd
        env = {**os.environ, "TERM": "xterm-256color"}
        try:
            self.proc = subprocess.Popen(
                [command],
                cwd=str(self.cwd),
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                env=env,
                start_new_session=True,
                close_fds=True,
            )
        except OSError:
            os.close(master_fd)
            raise
        finally:
            os.close(slave_fd)
        self.resize(120, 32)
        # Read all the time: with nobody attached, a full terminal buffer would stop the job.
        self._output = bytearray()
        self._eof = False
        self._arrived = threading.Condition()
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def _drain(self) -> None:
        while not self._closed:
            try:
                ready, _, _ = select.select([self.master_fd], [], [], 0.1)
                if not ready:
                    continue
                chunk = os.read(self.master_fd, 65536)
            except OSError:
                chunk = b""
            if not chunk:
                break
            if m := _REMOTE_URL_RE.search(chunk.decode("utf-8", errors="replace")):
                self.remote_url = m.group(0)
            with self._arrived:
                self._output += chunk
                del self._output[:-_BACKLOG]
                self._arrived.notify_all()
        with self._arrived:
            self._eof = True
            self._arrived.notify_all()

    @property
    def alive(self) -> bool:
        """Return True if the child process is still running."""
        return self.proc.poll() is None

    def write(self, data: str) -> None:
        """Send input bytes to the PTY master file descriptor."""
        if not self.alive:
            return
        pending = memoryview(data.encode("utf-8"))
        while pending:  # os.write may accept only part of a large paste
            pending = pending[os.write(self.master_fd, pending) :]

    def resize(self, cols: int, rows: int) -> None:
        """Update terminal window size via TIOCSWINSZ."""
        winsize = struct.pack("HHHH", min(max(1, rows), 0xFFFF), min(max(1, cols), 0xFFFF), 0, 0)
        with contextlib.suppress(OSError):
            fcntl.ioctl(self.master_fd, termios.TIOCSWINSZ, winsize)

    def read_chunk(self, size: int = 4096, timeout: float = 0.05) -> bytes | None:
        """Take unread output (returns None on timeout, b'' on EOF)."""
        with self._arrived:
            if not self._output and not self._eof:
                self._arrived.wait(timeout)
            if self._output:
                chunk = bytes(self._output[:size])
                del self._output[:size]
                return chunk
            return b"" if self._eof else None

    def terminate(self) -> None:
        """Terminate the child process group and close the PTY descriptor."""
        if self._closed:  # the fd number may already belong to something else
            return
        self._closed = True
        self._reader.join(timeout=2)  # it must not read a descriptor number used again
        if self.alive:
            with contextlib.suppress(OSError):
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            try:
                self.proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:  # pragma: no cover
                with contextlib.suppress(OSError):
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
        with contextlib.suppress(OSError):
            os.close(self.master_fd)

    def to_dict(self) -> dict[str, Any]:
        """Return serializable metadata for this PTY session."""
        return {
            "session_id": self.session_id,
            "command": self.command,
            "cwd": str(self.cwd),
            "alive": self.alive,
            "remote_url": self.remote_url,
            "created_at": self.created_at,
        }


class PtyManager:
    """Manages active and persistent PTY sessions for the Web UI terminal."""

    def __init__(self) -> None:
        self._sessions: dict[str, PtySession] = {}

    def get_or_create(self, session_id: str, command: str, cwd: Path) -> PtySession:
        """Return an existing live session or spawn a new whitelisted PTY session."""
        if command not in ALLOWED_PTY_COMMANDS:
            raise ValueError(
                f"Command '{command}' is not allowed. Allowed: {sorted(ALLOWED_PTY_COMMANDS)}"
            )
        existing = self._sessions.get(session_id)
        if existing is not None and existing.alive:
            return existing
        if existing is not None:
            self.kill(session_id)
        session = PtySession(session_id=session_id, command=command, cwd=cwd)
        self._sessions[session_id] = session
        return session

    def list_sessions(self) -> list[dict[str, Any]]:
        """List all tracked PTY sessions (cleaning up exited ones)."""
        for session_id, session in list(self._sessions.items()):
            if not session.alive:
                self.kill(session_id)
        return [s.to_dict() for s in self._sessions.values()]

    def kill(self, session_id: str) -> bool:
        """Terminate and remove a PTY session by ID."""
        session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        session.terminate()
        return True
