"""Interactive WebSocket PTY session manager supporting detach/re-attach for claude/agy/bash."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pty
import signal
import struct
import subprocess
import termios
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ALLOWED_PTY_COMMANDS = {"claude", "agy", "codex", "bash", "sh", "lgit"}


class PtySession:
    """Single pseudo-terminal subprocess session."""

    def __init__(self, session_id: str, command: str, cwd: Path) -> None:
        self.session_id = session_id
        self.command = command
        self.cwd = cwd.resolve()
        self.created_at = datetime.now(UTC).isoformat()

        master_fd, slave_fd = pty.openpty()
        self.master_fd = master_fd
        env = {**os.environ, "TERM": "xterm-256color"}
        self.proc = subprocess.Popen(
            [command],
            cwd=str(self.cwd),
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            env=env,
            preexec_fn=os.setsid,
            close_fds=True,
        )
        os.close(slave_fd)
        self.resize(120, 32)

    @property
    def alive(self) -> bool:
        """Return True if the child process is still running."""
        return self.proc.poll() is None

    def write(self, data: str) -> None:
        """Send input bytes to the PTY master file descriptor."""
        if self.alive:
            os.write(self.master_fd, data.encode("utf-8"))

    def resize(self, cols: int, rows: int) -> None:
        """Update terminal window size via TIOCSWINSZ."""
        winsize = struct.pack("HHHH", max(1, rows), max(1, cols), 0, 0)
        with contextlib.suppress(OSError):
            fcntl.ioctl(self.master_fd, termios.TIOCSWINSZ, winsize)

    def read_chunk(self, size: int = 4096, timeout: float = 0.05) -> bytes | None:
        """Non-blocking-friendly read of PTY output (returns None on timeout, b'' on EOF)."""
        import re
        import select

        try:
            ready, _, _ = select.select([self.master_fd], [], [], timeout)
            if not ready:
                return None
            chunk = os.read(self.master_fd, size)
            if chunk:
                text = chunk.decode("utf-8", errors="replace")
                m = re.search(
                    r"https://(claude\.ai/code/[^\s\x1b]+|antigravity\.google/[^\s\x1b]+|chatgpt\.com/codex[^\s\x1b]*)",
                    text,
                )
                if m:
                    self.remote_url = m.group(0)
            return chunk
        except OSError:
            return b""

    def terminate(self) -> None:
        """Terminate the child process group and close the PTY descriptor."""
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
            "remote_url": getattr(self, "remote_url", None),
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
        session = PtySession(session_id=session_id, command=command, cwd=cwd)
        self._sessions[session_id] = session
        return session

    def list_sessions(self) -> list[dict[str, Any]]:
        """List all tracked PTY sessions (cleaning up exited ones)."""
        return [s.to_dict() for s in self._sessions.values() if s.alive]

    def kill(self, session_id: str) -> bool:
        """Terminate and remove a PTY session by ID."""
        session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        session.terminate()
        return True
