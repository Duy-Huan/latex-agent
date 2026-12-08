"""The background server (`lgit up`/`down`) and the commands around it."""

from __future__ import annotations

import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from leafgit import server
from leafgit.cli import app as cli_app
from leafgit.registry import ProjectRegistry, RegistryError, register_repo

runner = CliRunner()


@pytest.fixture
def app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config_dir: Path) -> Iterator[Path]:
    folder = tmp_path / "app"
    monkeypatch.setenv("LEAFGIT_APP_DIR", str(folder))
    yield folder
    server.down()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_up_down_with_a_real_server(app_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    port = _free_port()
    res = runner.invoke(cli_app, ["up", "--port", str(port)])
    assert res.exit_code == 0, res.output
    assert f"{server.url(port)}/mcp" in res.output
    state = server.running()
    assert state and state["port"] == port
    assert server.up() == port  # already running
    with pytest.raises(server.ServiceError, match="Already running"):
        server.up(port + 1)
    info = runner.invoke(cli_app, ["info"])
    assert server.url(port) in info.output
    logs = runner.invoke(cli_app, ["logs"])
    assert logs.exit_code == 0
    assert "Stopped." in runner.invoke(cli_app, ["down"]).output
    assert server.running() is None
    assert "not running" in runner.invoke(cli_app, ["down"]).output
    assert "stopped" in runner.invoke(cli_app, ["info"]).output


def test_up_refuses_a_busy_port_and_reports_a_crash(
    app_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with socket.socket() as other:  # not a web server: it only holds the port
        other.bind(("127.0.0.1", 0))
        other.listen()
        res = runner.invoke(cli_app, ["up", "--port", str(other.getsockname()[1])])
    assert res.exit_code == 1
    assert "Something else" in res.output
    monkeypatch.setattr(server, "answers", lambda address: False)
    monkeypatch.setattr(sys, "executable", "/bin/false")
    with pytest.raises(server.ServiceError, match="did not start"):
        server.up(_free_port())
    assert server.running() is None


def test_installed_copy_sets_up_its_environment(
    app_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config_dir: Path
) -> None:
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("PYTHONPATH", "keep")
    monkeypatch.delenv("NOTEBOOKLM_HOME", raising=False)
    assert not server.is_installed()
    server.setup_env()
    assert os.environ["PATH"] == "/usr/bin"

    root = tmp_path / "usr-lib-leafgit"
    root.mkdir()
    (root / "lgit.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", root)
    server.setup_env()
    server.setup_env()
    assert os.environ["PATH"] == f"{root / 'bin'}{os.pathsep}/usr/bin"
    assert "PYTHONPATH" not in os.environ
    assert os.environ["NOTEBOOKLM_HOME"] == str(config_dir / "notebooklm")

    seen: dict[str, object] = {}

    class Crashed:
        pid = 1

        def __init__(self, *args: object, **kwargs: object) -> None:
            seen.update(kwargs)

        def poll(self) -> int:
            return 1

        def kill(self) -> None:
            pass

    monkeypatch.setattr(server.subprocess, "Popen", Crashed)
    monkeypatch.setattr(server, "listens", lambda port: False)
    monkeypatch.setattr(server, "answers", lambda address: False)
    with pytest.raises(server.ServiceError):
        server.up()
    env = seen["env"]
    assert isinstance(env, dict)
    assert env["PYTHONPATH"] == str(root)  # the plugins load their own libraries


def test_a_reused_pid_is_not_taken_for_the_server(app_dir: Path) -> None:
    app_dir.mkdir()
    (app_dir / "server.json").write_text(json.dumps({"pid": os.getpid(), "port": 1}))
    assert server.running() is None
    (app_dir / "server.json").write_text("nonsense")
    assert server.running() is None


def test_down_kills_a_server_that_ignores_the_request(
    app_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True)"
    proc = subprocess.Popen(
        [sys.executable, "-c", f"{code}; time.sleep(30)"],
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    assert proc.stdout is not None
    proc.stdout.readline()
    monkeypatch.setattr(server, "running", lambda: {"pid": proc.pid, "port": 1})
    monkeypatch.setattr(server, "STOP_TIMEOUT", 0.3)
    assert server.down() is True
    assert proc.wait(5) == -signal.SIGKILL
    assert server._alive(proc.pid) is False
    monkeypatch.setattr(server, "running", lambda: None)


def test_a_running_sync_is_not_interrupted(config_dir: Path) -> None:
    lock = config_dir / "sync-abc.lock"
    with lock.open("a+") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        with pytest.raises(server.SyncBusy), server.no_sync(timeout=0.6):
            pass
    with server.no_sync(timeout=0.6):
        pass


def test_register_and_unregister(
    config_dir: Path, sample_git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample_git_repo)
    res = runner.invoke(cli_app, ["register"])
    assert res.exit_code == 0, res.output
    project = ProjectRegistry().get_project("paper_repo")
    assert project.overleaf_id == "local_only"
    assert register_repo(ProjectRegistry(), sample_git_repo / "main.tex").name == "paper_repo"
    with pytest.raises(RegistryError, match="letters"):
        register_repo(ProjectRegistry(), sample_git_repo, "bad name")
    with pytest.raises(RegistryError, match="not in a Git repository"):
        register_repo(ProjectRegistry(), tmp_path)
    assert runner.invoke(cli_app, ["register", str(tmp_path)]).exit_code == 1
    assert "Removed 'paper_repo'" in runner.invoke(cli_app, ["unregister"]).output
    assert runner.invoke(cli_app, ["unregister"]).exit_code == 1


def test_logs_and_mcp_config(app_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "No log yet." in runner.invoke(cli_app, ["logs"]).output
    app_dir.mkdir()
    server.log_file().write_text("hello\n")
    calls: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    assert runner.invoke(cli_app, ["logs", "-f"]).exit_code == 0
    assert calls == [["tail", "-n", "100", "-f", str(server.log_file())]]
    assert "claude mcp add leafgit -- lgit mcp" in runner.invoke(cli_app, ["mcp-config"]).output


def test_up_refreshes_installed_paper_skills(
    app_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    (home / ".agents/global-skills").mkdir(parents=True)
    installer = tmp_path / "install.sh"
    installer.write_text("")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(server, "SKILLS_INSTALLER", installer)
    monkeypatch.setattr(server, "up", lambda port: 8765)
    calls: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    assert runner.invoke(cli_app, ["up"]).exit_code == 0
    assert calls == [[str(installer)]]


def test_an_error_page_still_counts_as_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(address: str, timeout: float) -> None:
        raise server.urllib.error.HTTPError(address, 401, "no", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(server.urllib.request, "urlopen", refused)
    assert server.answers("http://127.0.0.1:1") is True


def test_an_upgrade_restarts_the_running_server(
    app_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = _free_port()
    server.up(port)
    first = server.running()
    assert first
    monkeypatch.setattr(server, "__version__", "99.0.0")
    assert server.up() == port
    second = server.running()
    assert second and second["pid"] != first["pid"] and second["version"] == "99.0.0"


def test_files_in_the_home_folder_do_not_shadow_libraries(
    app_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "yaml.py").write_text("raise SystemExit('shadowed')\n")
    monkeypatch.setattr(server.Path, "home", lambda: home)
    assert server.up(_free_port())
