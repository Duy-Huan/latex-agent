"""The server must stop cleanly after Web UI event sockets have come and gone."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import uvicorn
from websockets.sync.client import connect

from leafgit.web.app import create_app


def test_server_stops_after_an_events_client_disconnects(config_dir: Path) -> None:
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(config_dir=config_dir), host="127.0.0.1", port=0, log_level="critical"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]

    with connect(f"ws://127.0.0.1:{port}/ws/events") as socket:
        socket.send("ignored by the server")
        time.sleep(0.2)
    time.sleep(0.2)

    server.should_exit = True
    thread.join(timeout=5)
    hung = thread.is_alive()
    server.force_exit = True
    thread.join(timeout=5)

    assert not hung, "shutdown waited on a handler for an already-closed WebSocket"
