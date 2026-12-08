"""100%-coverage unit tests for packaging/leafgit_host.py."""

from __future__ import annotations

import contextlib
import errno
import fcntl
import importlib.util
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_REAL_SUBPROCESS_RUN = subprocess.run
_REAL_SUBPROCESS_POPEN = subprocess.Popen
_REPO_ROOT = Path(__file__).resolve().parent.parent
_MODULE_PATH = _REPO_ROOT / "packaging" / "leafgit_host.py"


def _load_host_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("leafgit_host", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["leafgit_host"] = module
    spec.loader.exec_module(module)
    return module


host = _load_host_module()


class ExecIntercepted(Exception):
    """Raised by the fake os.execvp so tests can inspect the exec call."""

    def __init__(self, file: str, argv: list[str]) -> None:
        super().__init__(f"execvp({file!r}, {argv!r})")
        self.file = file
        self.argv = argv


class FakeResponse:
    """Minimal context-manager response for urllib.request.urlopen."""

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class FakePopen:
    """Fake Firefox process for subprocess.Popen."""

    def __init__(
        self,
        *,
        poll_results: list[int | None] | None = None,
        wait_timeout: bool = False,
    ) -> None:
        self._poll_results = list(poll_results or [None])
        self._wait_timeout = wait_timeout
        self.terminated = False
        self.killed = False
        self.wait_timeouts_passed: list[float | None] = []

    def poll(self) -> int | None:
        if len(self._poll_results) > 1:
            return self._poll_results.pop(0)
        return self._poll_results[0]

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        self.wait_timeouts_passed.append(timeout)
        if self._wait_timeout:
            raise subprocess.TimeoutExpired(cmd=["firefox"], timeout=timeout or 0)
        return 0

    def kill(self) -> None:
        self.killed = True


class FakeTTY(io.StringIO):
    """Stream with controllable isatty() return value."""

    def __init__(self, tty: bool) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


RunHandler = Callable[[list[str], dict[str, Any]], subprocess.CompletedProcess[str] | None]


@dataclass
class FakeHostEnv:
    """Isolated host paths and strict command/network fakes."""

    tmp_path: Path
    home: Path
    mnt: Path
    config: Path
    bridge: Path
    dropin: Path
    firefox_profile: Path
    runtime: Path
    toolbox_marker: Path
    selinux: Path
    run_calls: list[tuple[list[str], dict[str, Any]]] = field(default_factory=list)
    popen_calls: list[tuple[list[str], dict[str, Any]]] = field(default_factory=list)
    exec_calls: list[tuple[str, list[str]]] = field(default_factory=list)
    urlopen_calls: list[tuple[str, Any]] = field(default_factory=list)
    sleep_calls: list[float] = field(default_factory=list)
    binaries: dict[str, str | None] = field(default_factory=dict)
    run_handlers: list[RunHandler] = field(default_factory=list)
    popen_handler: Callable[[list[str], dict[str, Any]], Any] | None = None
    urlopen_handler: Callable[[str, Any], Any] | None = None
    sleep_hook: Callable[[float], None] | None = None

    def add_run_handler(self, handler: RunHandler) -> None:
        self.run_handlers.append(handler)

    def stub_command(
        self,
        expected_cmd: list[str] | tuple[str, ...],
        *,
        returncode: int = 0,
        stdout: str = "",
        stderr: str = "",
    ) -> None:
        expected = list(expected_cmd)

        def _handler(
            cmd: list[str], kwargs: dict[str, Any]
        ) -> subprocess.CompletedProcess[str] | None:
            if cmd == expected:
                return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
            return None

        self.run_handlers.append(_handler)

    def allow_container_lifecycle(
        self,
        *,
        is_running: bool = False,
        ready: bool = True,
        extra_handlers: list[RunHandler] | None = None,
    ) -> None:
        """Allow standard systemctl + readiness checks for container lifecycle tests."""
        state = {"running": is_running}

        def _lifecycle(
            cmd: list[str], kwargs: dict[str, Any]
        ) -> subprocess.CompletedProcess[str] | None:
            if cmd == ["systemctl", "--user", "is-active", "--quiet", "leafgit.service"]:
                return subprocess.CompletedProcess(cmd, 0 if state["running"] else 3, "", "")
            if cmd == ["rpm", "-q", "--qf", "%{VERSION}", "leafgit"]:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            if cmd == ["podman", "inspect", "leafgit", "--format", "{{.ImageName}}"]:
                return subprocess.CompletedProcess(cmd, 125, "", "no such container")
            if cmd == ["systemctl", "--user", "daemon-reload"]:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd == ["systemctl", "--user", "start", "leafgit.service"]:
                state["running"] = True
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd == ["systemctl", "--user", "restart", "leafgit.service"]:
                state["running"] = True
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd == ["systemctl", "--user", "stop", "leafgit.service"]:
                state["running"] = False
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[:3] == ["systemctl", "--user", "enable"] or cmd[:3] == [
                "systemctl",
                "--user",
                "disable",
            ]:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return None

        self.run_handlers.append(_lifecycle)
        for handler in extra_handlers or []:
            self.run_handlers.append(handler)

        def _urlopen(url: str, timeout: Any) -> Any:
            if ready:
                return FakeResponse()
            raise OSError("connection refused")

        self.urlopen_handler = _urlopen

    def fake_run(
        self, cmd: list[str] | tuple[str, ...], **kwargs: Any
    ) -> subprocess.CompletedProcess[str]:
        argv = [str(part) for part in cmd]
        if any("\x00" in part for part in argv):
            raise ValueError("embedded null byte")
        self.run_calls.append((argv, kwargs))
        for handler in reversed(self.run_handlers):
            result = handler(argv, kwargs)
            if result is not None:
                return result
        pytest.fail(f"Unexpected subprocess.run call: {argv!r}")

    def fake_popen(self, cmd: list[str] | tuple[str, ...], **kwargs: Any) -> Any:
        argv = [str(part) for part in cmd]
        if any("\x00" in part for part in argv):
            raise ValueError("embedded null byte")
        self.popen_calls.append((argv, kwargs))
        if self.popen_handler is None:
            pytest.fail(f"Unexpected subprocess.Popen call: {argv!r}")
        return self.popen_handler(argv, kwargs)

    def fake_execvp(self, file: str, args: list[str]) -> Any:
        argv = [str(part) for part in args]
        self.exec_calls.append((file, argv))
        raise ExecIntercepted(file, argv)

    def fake_urlopen(self, url: str, timeout: Any = None) -> Any:
        self.urlopen_calls.append((url, timeout))
        if self.urlopen_handler is None:
            pytest.fail(f"Unexpected urllib.request.urlopen call: {url!r}")
        return self.urlopen_handler(url, timeout)

    def fake_sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)
        if self.sleep_hook is not None:
            self.sleep_hook(seconds)

    def fake_which(self, name: str) -> str | None:
        return self.binaries.get(name)


@pytest.fixture(autouse=True)
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeHostEnv:
    """Redirect all host paths into tmp_path and block every real host command."""
    home = tmp_path / "home"
    mnt = tmp_path / "mnt"
    runtime = tmp_path / "runtime"
    home.mkdir()
    mnt.mkdir()
    runtime.mkdir()

    config = home / ".config" / "leafgit"
    bridge = config / "bridge"
    dropin = home / ".config" / "containers" / "systemd" / "leafgit.container.d" / "mounts.conf"
    firefox_profile = home / ".local" / "share" / "leafgit" / "firefox"
    toolbox_marker = tmp_path / "run" / ".toolboxenv"
    selinux = tmp_path / "sys" / "fs" / "selinux" / "enforce"

    fake = FakeHostEnv(
        tmp_path=tmp_path,
        home=home,
        mnt=mnt,
        config=config,
        bridge=bridge,
        dropin=dropin,
        firefox_profile=firefox_profile,
        runtime=runtime,
        toolbox_marker=toolbox_marker,
        selinux=selinux,
    )

    monkeypatch.setattr(host, "HOME", home)
    monkeypatch.setattr(host, "CONFIG", config)
    monkeypatch.setattr(host, "BRIDGE", bridge)
    monkeypatch.setattr(host, "DROPIN", dropin)
    monkeypatch.setattr(host, "FIREFOX_PROFILE", firefox_profile)
    monkeypatch.setattr(host, "MOUNT_LIST", home / ".local/share/leafgit/mounts.json")
    monkeypatch.setattr(host, "RUNTIME", runtime)
    monkeypatch.setattr(host, "TOOLBOX_MARKER", toolbox_marker)
    monkeypatch.setattr(host, "SELINUX", selinux)
    monkeypatch.setattr(host, "ROOTS", [home, mnt])

    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    monkeypatch.setattr(host.time, "sleep", fake.fake_sleep)
    monkeypatch.setattr(host.subprocess, "run", fake.fake_run)
    monkeypatch.setattr(host.subprocess, "Popen", fake.fake_popen)
    monkeypatch.setattr(host.os, "execvp", fake.fake_execvp)
    monkeypatch.setattr(host.urllib.request, "urlopen", fake.fake_urlopen)
    monkeypatch.setattr(host.shutil, "which", fake.fake_which)

    return fake


def _run_real_git(args: list[str], cwd: Path) -> None:
    """Invoke real git while subprocess.Popen is monkeypatched."""
    saved_popen = subprocess.Popen
    subprocess.Popen = _REAL_SUBPROCESS_POPEN  # type: ignore[misc]
    try:
        _REAL_SUBPROCESS_RUN(["git", *args], cwd=cwd, check=True, capture_output=True)
    finally:
        subprocess.Popen = saved_popen  # type: ignore[misc]


def _init_git_repo(repo: Path) -> Path:
    """Create a real Git repository with an initial commit using the saved subprocess.run."""
    repo.mkdir(parents=True, exist_ok=True)
    _run_real_git(["init", "-b", "main"], cwd=repo)
    _run_real_git(["config", "user.email", "tester@example.com"], cwd=repo)
    _run_real_git(["config", "user.name", "Tester"], cwd=repo)
    (repo / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    _run_real_git(["add", "."], cwd=repo)
    _run_real_git(["commit", "-m", "initial"], cwd=repo)
    return repo


def _add_git_worktree(main_repo: Path, worktree: Path, branch: str = "wt-branch") -> Path:
    """Add a real Git worktree from main_repo."""
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _run_real_git(["worktree", "add", "-b", branch, str(worktree)], cwd=main_repo)
    return worktree


def _create_cookie_db(
    db_path: Path,
    rows: list[tuple[str, str, str, str, int, int, int, str]],
    *,
    wal_open: bool = False,
) -> sqlite3.Connection | None:
    """Create a real Firefox moz_cookies SQLite DB, optionally leaving a WAL writer open."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    if wal_open:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute(
        "CREATE TABLE moz_cookies ("
        "name TEXT, value TEXT, host TEXT, path TEXT, "
        "expiry INTEGER, isSecure INTEGER, isHttpOnly INTEGER, originAttributes TEXT)"
    )
    conn.executemany(
        "INSERT INTO moz_cookies VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    if wal_open:
        return conn
    conn.close()
    return None


# ---------------------------------------------------------------------------
# Basic helpers: run(), shared_dir(), write_file(), read_json(), status helpers
# ---------------------------------------------------------------------------


def test_run_error_formatting_and_unchecked(env: FakeHostEnv) -> None:
    env.stub_command(["cmd", "err"], returncode=1, stdout="out", stderr="boom\n")
    with pytest.raises(host.HostError, match="cmd err: boom"):
        host.run("cmd", "err")

    env.stub_command(["cmd", "out-only"], returncode=2, stdout="from stdout\n", stderr="")
    with pytest.raises(host.HostError, match="cmd out-only: from stdout"):
        host.run("cmd", "out-only")

    env.stub_command(["cmd", "silent"], returncode=7, stdout="", stderr="")
    with pytest.raises(host.HostError, match="cmd silent: exit 7"):
        host.run("cmd", "silent")

    proc = host.run("cmd", "silent", check=False)
    assert proc.returncode == 7


def test_shared_dir_creates_and_refuses_symlinked_bridge(env: FakeHostEnv) -> None:
    created = host.shared_dir(env.bridge / "status")
    assert created == env.bridge / "status"
    assert created.is_dir()

    # Replace bridge with a symlink pointing outside CONFIG.
    shutil.rmtree(env.bridge)
    victim = env.tmp_path / "victim"
    victim.mkdir()
    env.bridge.symlink_to(victim)

    with pytest.raises(host.HostError, match="must not be a symbolic link or a file"):
        host.shared_dir(env.bridge)

    # Regular file in place of bridge is also refused.
    env.bridge.unlink()
    env.bridge.write_text("not a dir", encoding="utf-8")
    with pytest.raises(host.HostError, match="must not be a symbolic link or a file"):
        host.shared_dir(env.bridge)


def test_shared_dir_does_not_create_subdir_inside_symlink_target(env: FakeHostEnv) -> None:
    env.config.mkdir(parents=True, exist_ok=True)
    victim = env.tmp_path / "victim"
    victim.mkdir()
    env.bridge.symlink_to(victim)

    with pytest.raises(host.HostError, match="must not be a symbolic link or a file"):
        host.shared_dir(env.bridge / "requests")
    assert not (victim / "requests").exists()


def test_shared_dir_refuses_dangling_symlink_as_host_error(env: FakeHostEnv) -> None:
    env.config.mkdir(parents=True, exist_ok=True)
    env.bridge.symlink_to(env.tmp_path / "nonexistent_target")

    with pytest.raises(host.HostError, match="must not be a symbolic link or a file"):
        host.shared_dir(env.bridge)


def test_write_file_replaces_symlink_without_touching_target(env: FakeHostEnv) -> None:
    target = env.tmp_path / "secret.txt"
    target.write_text("original-secret", encoding="utf-8")
    link = env.tmp_path / "status.json"
    link.symlink_to(target)

    host.write_file(link, "new-content")

    assert not link.is_symlink()
    assert link.read_text(encoding="utf-8") == "new-content"
    assert target.read_text(encoding="utf-8") == "original-secret"


def test_set_status_and_get_state(env: FakeHostEnv) -> None:
    assert host.get_state("missing") == ""
    host.set_status("login-overleaf", "waiting", "Open Firefox", extra="ok")
    assert host.get_state("login-overleaf") == "waiting"
    raw = json.loads((env.bridge / "status" / "login-overleaf.json").read_text(encoding="utf-8"))
    assert raw["message"] == "Open Firefox"
    assert raw["extra"] == "ok"

    # Non-dict JSON returns empty state string.
    (env.bridge / "status" / "bad.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert host.get_state("bad") == ""


# ---------------------------------------------------------------------------
# Path validation: allowed(), labelled(), git_folder(), mounts_for()
# ---------------------------------------------------------------------------


def test_allowed_rejects_disallowed_paths(env: FakeHostEnv) -> None:
    rejected = [
        env.home,
        env.mnt,
        env.tmp_path / "outside" / "paper",
        env.home / ".ssh",
        env.home / "papers" / ".hidden",
        env.home / ".hidden" / "paper",
        env.home / "bad:colon",
        env.home / "bad%percent",
        env.home / "bad$dollar",
        env.home / "has space",
        env.home / "has\nnewline",
    ]
    for path in rejected:
        with pytest.raises(host.HostError):
            host.allowed(path)


def test_allowed_accepts_home_mnt_and_vietnamese(env: FakeHostEnv) -> None:
    host.allowed(env.home / "paper")
    host.allowed(env.mnt / "drive" / "paper")
    host.allowed(env.home / "bài_báo_khoa_học")


def test_mounts_for_rejects_invalid_repos_and_gitdirs(env: FakeHostEnv) -> None:
    # Symlink resolving outside ROOTS.
    outside_repo = _init_git_repo(env.tmp_path / "outside_repo")
    symlink_repo = env.home / "escape_link"
    symlink_repo.symlink_to(outside_repo)
    with pytest.raises(host.HostError):
        host.mounts_for(symlink_repo)

    # Missing folder and regular file.
    with pytest.raises(host.HostError, match="does not exist"):
        host.mounts_for(env.home / "does_not_exist")
    plain_file = env.home / "plain_file"
    plain_file.write_text("hi", encoding="utf-8")
    with pytest.raises(host.HostError, match="does not exist"):
        host.mounts_for(plain_file)

    # Non-repo directory.
    non_repo = env.home / "not_a_repo"
    non_repo.mkdir()
    with pytest.raises(host.HostError, match="not a Git repository"):
        host.mounts_for(non_repo)

    # Symlinked .git inside a folder.
    real_repo = _init_git_repo(env.home / "real_repo")
    sym_git_repo = env.home / "sym_git_repo"
    sym_git_repo.mkdir()
    (sym_git_repo / ".git").symlink_to(real_repo / ".git")
    with pytest.raises(host.HostError, match="symbolic link"):
        host.mounts_for(sym_git_repo)

    # .git file pointing to ~/.ssh or a plain directory.
    ssh_dir = env.home / ".ssh"
    ssh_dir.mkdir()
    plain_dir = env.home / "plain_dir"
    plain_dir.mkdir()
    for idx, target in enumerate([ssh_dir, plain_dir]):
        bad = env.home / f"arbitrary_{idx}"
        bad.mkdir()
        (bad / ".git").write_text(f"gitdir: {target}\n", encoding="utf-8")
        with pytest.raises(host.HostError, match="only normal Git repositories"):
            host.mounts_for(bad)

    # Submodule (.git/modules/<sub>).
    sub_git = real_repo / ".git" / "modules" / "sub"
    sub_git.mkdir(parents=True)
    (sub_git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (sub_git / "objects").mkdir()
    sub_repo = env.home / "submodule_dir"
    sub_repo.mkdir()
    (sub_repo / ".git").write_text(f"gitdir: {sub_git}\n", encoding="utf-8")
    with pytest.raises(host.HostError, match="only normal Git repositories"):
        host.mounts_for(sub_repo)

    # Relative gitdir and malformed gitdir contents.
    for idx, content in enumerate(
        [
            "gitdir: ../plain_dir\n",
            "gitdir: relative/path\n",
            "not-a-gitdir\n",
            "gitdir:\n",
            "",
        ]
    ):
        bad = env.home / f"malformed_{idx}"
        bad.mkdir()
        (bad / ".git").write_text(content, encoding="utf-8")
        with pytest.raises(host.HostError, match="only normal Git repositories"):
            host.mounts_for(bad)

    # Worktree whose main repo is outside ROOTS.
    outside_wt = _add_git_worktree(outside_repo, env.home / "wt_from_outside")
    with pytest.raises(host.HostError, match="only folders inside"):
        host.mounts_for(outside_wt)

    # Worktree whose main repo is in a hidden folder.
    hidden_main = _init_git_repo(env.home / ".hidden_main")
    hidden_wt = _add_git_worktree(hidden_main, env.home / "wt_from_hidden")
    with pytest.raises(host.HostError, match="hidden folders"):
        host.mounts_for(hidden_wt)


def test_mounts_for_accepts_normal_vietnamese_and_real_worktree(env: FakeHostEnv) -> None:
    vn_repo = _init_git_repo(env.home / "bài_báo")
    assert host.mounts_for(vn_repo) == [vn_repo.resolve()]

    main_repo = _init_git_repo(env.home / "main_paper")
    wt = _add_git_worktree(main_repo, env.home / "review_wt")
    mounts = host.mounts_for(wt)
    assert mounts == [wt.resolve(), (main_repo / ".git").resolve()]


def test_labelled_selinux_filesystem_checks(env: FakeHostEnv) -> None:
    repo = _init_git_repo(env.home / "paper")
    # Without SELINUX marker, findmnt must NOT be called.
    assert host.mounts_for(repo) == [repo.resolve()]
    assert env.run_calls == []

    # Enable SELINUX marker.
    env.selinux.parent.mkdir(parents=True, exist_ok=True)
    env.selinux.write_text("1\n", encoding="utf-8")

    # fuse.rclone is rejected.
    env.stub_command(
        ["findmnt", "-n", "-o", "FSTYPE", "-T", str(repo.resolve())],
        stdout="fuse.rclone\n",
    )
    with pytest.raises(host.HostError, match="fuse.rclone"):
        host.mounts_for(repo)

    # btrfs is accepted.
    env.stub_command(
        ["findmnt", "-n", "-o", "FSTYPE", "-T", str(repo.resolve())],
        stdout="btrfs\n",
    )
    assert host.mounts_for(repo) == [repo.resolve()]

    # Worktree checks both the worktree dir and the shared .git dir under SELinux.
    wt = _add_git_worktree(repo, env.home / "wt_selinux")
    env.stub_command(
        ["findmnt", "-n", "-o", "FSTYPE", "-T", str(wt.resolve())],
        stdout="btrfs\n",
    )
    env.stub_command(
        ["findmnt", "-n", "-o", "FSTYPE", "-T", str((repo / ".git").resolve())],
        stdout="fuse.rclone\n",
    )
    with pytest.raises(host.HostError, match="fuse.rclone"):
        host.mounts_for(wt)

    env.stub_command(
        ["findmnt", "-n", "-o", "FSTYPE", "-T", str((repo / ".git").resolve())],
        stdout="btrfs\n",
    )
    assert host.mounts_for(wt) == [wt.resolve(), (repo / ".git").resolve()]


# ---------------------------------------------------------------------------
# write_mounts() and mount list resilience
# ---------------------------------------------------------------------------


def test_write_mounts_exact_text_nested_filtering_and_idempotence(
    env: FakeHostEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    main_repo = _init_git_repo(env.home / "main_paper")
    wt = _add_git_worktree(main_repo, env.home / "wt_paper")
    nested_repo = _init_git_repo(main_repo / "nested_repo")
    vanished = env.home / "gone_repo"
    tampered = env.home / ".ssh"
    tampered.mkdir()

    host.save_registered(
        [
            str(main_repo),
            str(wt),
            str(nested_repo),
            str(vanished),
            str(tampered),
            str(env.home / "nul\x00path"),
        ]
    )

    changed = host.write_mounts()
    assert changed is True
    stderr = capsys.readouterr().err
    assert "Skipped:" in stderr
    assert str(vanished) in stderr
    assert str(tampered) in stderr

    # main_paper already contains nested_repo and main_paper/.git, leaving main_paper and wt_paper.
    expected_paths = sorted([main_repo.resolve(), wt.resolve()])
    expected_text = "# Generated by `lgit register`\n[Container]\n" + "".join(
        f"Volume={p}:{p}:z\n" for p in expected_paths
    )
    assert env.dropin.read_text(encoding="utf-8") == expected_text

    # Second call with no changes returns False.
    assert host.write_mounts() is False


def test_write_mounts_handles_malicious_or_corrupt_mount_list(env: FakeHostEnv) -> None:
    projects = host.MOUNT_LIST
    projects.parent.mkdir(parents=True)
    empty_dropin = "# Generated by `lgit register`\n[Container]\n"

    # 1. Symlink to a real file containing mounts -> ignored.
    secret = env.tmp_path / "elsewhere.json"
    repo = _init_git_repo(env.home / "paper")
    secret.write_text(json.dumps({"mounts": [str(repo)]}), encoding="utf-8")
    projects.symlink_to(secret)
    assert host.write_mounts() is True
    assert env.dropin.read_text(encoding="utf-8") == empty_dropin
    projects.unlink()

    # 2. FIFO -> must not hang, treated as empty.
    os.mkfifo(projects)
    assert host.write_mounts() is False
    assert env.dropin.read_text(encoding="utf-8") == empty_dropin
    projects.unlink()

    # 3. Garbage text.
    projects.write_text("{not valid json", encoding="utf-8")
    assert host.write_mounts() is False
    assert env.dropin.read_text(encoding="utf-8") == empty_dropin

    # 4. Wrong JSON types.
    for payload in ["[1, 2, 3]", '"string"', '{"mounts": "not-a-list"}']:
        projects.write_text(payload, encoding="utf-8")
        assert host.registered() == []


# ---------------------------------------------------------------------------
# Container lifecycle: no_sync, answers, wait_ready, start, up, down, status, update, mcp_config
# ---------------------------------------------------------------------------


def test_no_sync_waits_for_flock_releases_locks_and_ignores_symlinks(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.config.mkdir(parents=True, exist_ok=True)
    lock_file = env.config / "sync-paper.lock"
    lock_file.write_text("", encoding="utf-8")

    # Symlinked lock file should be ignored without touching target.
    real_target = env.tmp_path / "other.lock"
    real_target.write_text("keep", encoding="utf-8")
    (env.config / "sync-link.lock").symlink_to(real_target)

    # Hold real exclusive flock on lock_file, then release on second sleep.
    holder_fd = os.open(lock_file, os.O_RDWR)
    fcntl.flock(holder_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    released = False

    def _release_on_second_sleep(_seconds: float) -> None:
        nonlocal released
        if len(env.sleep_calls) >= 2 and not released:
            released = True
            os.close(holder_fd)

    env.sleep_hook = _release_on_second_sleep

    with host.no_sync():
        assert released is True
        # While inside no_sync(), another fd cannot acquire LOCK_EX | LOCK_NB.
        probe_fd = os.open(lock_file, os.O_RDWR)
        try:
            with pytest.raises(OSError) as exc_info:
                fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert exc_info.value.errno in (errno.EACCES, errno.EAGAIN)
        finally:
            os.close(probe_fd)

    # After exiting no_sync(), lock is released and acquirable again.
    after_fd = os.open(lock_file, os.O_RDWR)
    try:
        fcntl.flock(after_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(after_fd)

    # Timeout case: hold flock with a tiny SYNC_TIMEOUT.
    monkeypatch.setattr(host, "SYNC_TIMEOUT", 0.0)
    env.sleep_hook = None
    blocker_fd = os.open(lock_file, os.O_RDWR)
    fcntl.flock(blocker_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with pytest.raises(host.HostError, match="sync is still running"), host.no_sync():
            pytest.fail("no_sync() should have timed out")
    finally:
        os.close(blocker_fd)


def test_answers_and_wait_ready(env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    env.urlopen_handler = lambda url, timeout: FakeResponse()
    assert host.answers(host.WEB_URL) is True

    def _http_error(url: str, timeout: Any) -> Any:
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]

    env.urlopen_handler = _http_error
    assert host.answers(host.WEB_URL) is True

    def _os_error(url: str, timeout: Any) -> Any:
        raise OSError("refused")

    env.urlopen_handler = _os_error
    assert host.answers(host.WEB_URL) is False

    # wait_ready polls until ready.
    attempts = {"n": 0}

    def _eventually_ready(url: str, timeout: Any) -> Any:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise OSError("not ready")
        return FakeResponse()

    env.urlopen_handler = _eventually_ready
    host.wait_ready()
    assert attempts["n"] == 3

    # wait_ready times out cleanly.
    monkeypatch.setattr(host, "READY_TIMEOUT", 0.0)
    env.urlopen_handler = _os_error
    with pytest.raises(host.HostError, match="did not become ready"):
        host.wait_ready()


def test_start_not_running_running_unchanged_and_running_changed(env: FakeHostEnv) -> None:
    # 1. Not running -> starts service.
    env.allow_container_lifecycle(is_running=False)
    host.start()
    cmds = [c for c, _ in env.run_calls]
    assert ["systemctl", "--user", "start", "leafgit.service"] in cmds
    assert ["systemctl", "--user", "restart", "leafgit.service"] not in cmds
    assert (env.bridge / "ready").is_file()
    assert (env.home / ".config" / "overleaf-cli").is_dir()

    # 2. Running and unchanged -> neither start nor restart.
    env.run_calls.clear()
    host.start()
    cmds = [c for c, _ in env.run_calls]
    assert ["systemctl", "--user", "daemon-reload"] in cmds
    assert ["systemctl", "--user", "start", "leafgit.service"] not in cmds
    assert ["systemctl", "--user", "restart", "leafgit.service"] not in cmds

    # 3. Running and changed -> restarts service.
    repo = _init_git_repo(env.home / "new_paper")
    host.save_registered([str(repo)])
    env.run_calls.clear()
    host.start()
    cmds = [c for c, _ in env.run_calls]
    assert ["systemctl", "--user", "restart", "leafgit.service"] in cmds
    assert ["systemctl", "--user", "start", "leafgit.service"] not in cmds


def test_up_and_down_lifecycle(env: FakeHostEnv, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _init_git_repo(env.home / "paper")
    host.save_registered([str(repo)])
    env.allow_container_lifecycle(is_running=False)

    host.up()
    out = capsys.readouterr().out
    assert host.WEB_URL in out
    assert host.MCP_URL in out
    cmds = [c for c, _ in env.run_calls]
    assert ["systemctl", "--user", "enable", "leafgit-bridge.service"] in cmds
    assert ["systemctl", "--user", "enable", "--now", "leafgit-bridge.path"] in cmds
    assert env.dropin.is_file()
    assert (env.bridge / "ready").is_file()

    # Now run down(): removes drop-in and ready file, disables units, keeps the mount list.
    env.run_calls.clear()
    host.down()
    out = capsys.readouterr().out
    assert "LeafGit stopped." in out
    cmds = [c for c, _ in env.run_calls]
    assert ["systemctl", "--user", "disable", "--now", "leafgit-bridge.path"] in cmds
    assert ["systemctl", "--user", "disable", "leafgit-bridge.service"] in cmds
    assert ["systemctl", "--user", "stop", "leafgit.service"] in cmds
    assert ["systemctl", "--user", "daemon-reload"] in cmds
    assert not env.dropin.exists()
    assert not env.dropin.parent.exists()
    assert not (env.bridge / "ready").exists()
    assert host.MOUNT_LIST.is_file()
    assert host.registered() == [str(repo)]


def test_status_and_mcp_config(env: FakeHostEnv, capsys: pytest.CaptureFixture[str]) -> None:
    # status() when inactive and no projects.
    env.stub_command(
        ["systemctl", "--user", "is-active", "leafgit.service"], returncode=3, stdout=""
    )
    env.urlopen_handler = lambda url, timeout: (_ for _ in ()).throw(OSError("down"))
    host.status()
    out = capsys.readouterr().out
    assert "Container: not installed" in out
    assert "(no answer)" in out
    assert "(none; run `lgit register` in a repo)" in out

    # status() when active and a project is registered.
    repo = _init_git_repo(env.home / "paper")
    host.save_registered([str(repo)])
    env.stub_command(
        ["systemctl", "--user", "is-active", "leafgit.service"],
        returncode=0,
        stdout="active\n",
    )
    env.urlopen_handler = lambda url, timeout: FakeResponse()
    host.status()
    out = capsys.readouterr().out
    assert "Container: active" in out
    assert f"{host.WEB_URL} (ok)" in out
    assert f"{host.MCP_URL} (ok)" in out
    assert str(repo) in out

    # mcp_config() outputs Claude Code and Antigravity snippets.
    host.mcp_config()
    out = capsys.readouterr().out
    assert f"{host.MCP_URL}?agent=claude" in out
    assert f"{host.MCP_URL}?agent=agy" in out


# ---------------------------------------------------------------------------
# forward()
# ---------------------------------------------------------------------------


def test_forward_tty_visibility_hint_and_autostart(
    env: FakeHostEnv,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _init_git_repo(env.home / "paper")
    sub = repo / "sections"
    sub.mkdir()
    unregistered = _init_git_repo(env.home / "unreg")
    plain = env.home / "plain"
    plain.mkdir()

    # Not running -> starts LeafGit; both stdin & stdout TTY -> -t; visible -> -w.
    host.save_registered([str(repo)])
    env.allow_container_lifecycle(is_running=False)
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(True))
    monkeypatch.setattr(host.sys, "stdout", FakeTTY(True))

    with pytest.raises(ExecIntercepted) as exc_info:
        host.forward(["status"], sub)
    assert exc_info.value.file == "podman"
    assert exc_info.value.argv == [
        "podman",
        "exec",
        "-i",
        "-t",
        "-w",
        str(sub),
        "leafgit",
        "lgit",
        "status",
    ]
    assert ["systemctl", "--user", "start", "leafgit.service"] in [c for c, _ in env.run_calls]

    # Only stdin TTY or only stdout TTY -> no -t.
    for in_tty, out_tty in [(True, False), (False, True), (False, False)]:
        monkeypatch.setattr(host.sys, "stdin", FakeTTY(in_tty))
        monkeypatch.setattr(host.sys, "stdout", FakeTTY(out_tty))
        with pytest.raises(ExecIntercepted) as exc_info:
            host.forward(["status"], sub)
        assert "-t" not in exc_info.value.argv
        assert "-w" in exc_info.value.argv

    # Unregistered git repo -> no -w, prints hint on stderr.
    capsys.readouterr()
    with pytest.raises(ExecIntercepted) as exc_info:
        host.forward(["status"], unregistered)
    assert "-w" not in exc_info.value.argv
    assert "Run `lgit register`" in capsys.readouterr().err

    # Plain non-repo folder -> no -w, no hint.
    with pytest.raises(ExecIntercepted) as exc_info:
        host.forward(["status"], plain)
    assert "-w" not in exc_info.value.argv
    assert capsys.readouterr().err == ""


# ---------------------------------------------------------------------------
# register() and unregister()
# ---------------------------------------------------------------------------


def test_register_validation_derivation_and_errors(env: FakeHostEnv) -> None:
    # Outside any Git repo -> error.
    plain = env.home / "plain"
    plain.mkdir()
    with pytest.raises(host.HostError, match="not in a Git repository"):
        host.register(plain, "", "")

    repo = _init_git_repo(env.home / "bài_báo")
    sub = repo / "chapters"
    sub.mkdir()

    # Bad name and bad overleaf ID (including underscores other than "local_only").
    with pytest.raises(host.HostError, match="project name"):
        host.register(repo, "-bad", "")
    with pytest.raises(host.HostError, match="project name"):
        host.register(repo, "bad name", "")
    for bad_id in ("bad-id!", "foo_bar", "local_only_2", "_local", "a" * 65):
        with pytest.raises(host.HostError, match="Overleaf ID"):
            host.register(repo, "valid", bad_id)

    # Omitting Overleaf ID defaults to "local_only", and explicit "local_only" is accepted.
    env.allow_container_lifecycle(is_running=False)
    local_only_cmd = [
        "podman",
        "exec",
        "leafgit",
        "lgit",
        "project",
        "add",
        "--overleaf-id",
        "local_only",
        "--",
        "b-i_b-o",
        str(repo.resolve()),
    ]
    env.stub_command(local_only_cmd, returncode=0)
    assert host.register(sub, "", "") == ("b-i_b-o", repo.resolve())
    assert host.register(sub, "", "local_only") == ("b-i_b-o", repo.resolve())

    # Name derived from folder (non-ASCII replaced with '-'), works from subdirectory.
    add_cmd = [
        "podman",
        "exec",
        "leafgit",
        "lgit",
        "project",
        "add",
        "--overleaf-id",
        "abc123",
        "--",
        "b-i_b-o",
        str(repo.resolve()),
    ]
    env.stub_command(add_cmd, returncode=0)
    name, registered_repo = host.register(sub, "", "abc123")
    assert name == "b-i_b-o"
    assert registered_repo == repo.resolve()
    assert host.registered() == [str(repo.resolve())]

    # "already exists" (even line-wrapped) is tolerated and does not duplicate the mount list.
    env.stub_command(add_cmd, returncode=1, stdout="Project b-i_b-o\n  already   exists\n")
    name2, _ = host.register(repo, "", "abc123")
    assert name2 == "b-i_b-o"
    assert host.registered() == [str(repo.resolve())]

    # Another failure from podman exec is reported.
    env.stub_command(add_cmd, returncode=1, stdout="", stderr="container failure")
    with pytest.raises(host.HostError, match="container failure"):
        host.register(repo, "", "abc123")


def test_unregister_existing_and_deleted_repo(env: FakeHostEnv) -> None:
    repo = _init_git_repo(env.home / "paper")
    env.allow_container_lifecycle(is_running=True)

    with pytest.raises(host.HostError, match="is not registered"):
        host.unregister(repo)

    host.save_registered([str(repo.resolve())])
    # Delete the repo from disk before unregistering.
    shutil.rmtree(repo)
    assert not repo.exists()

    removed = host.unregister(repo)
    assert removed == repo.resolve()
    assert host.registered() == []


# ---------------------------------------------------------------------------
# bridge() and open_project()
# ---------------------------------------------------------------------------


def test_bridge_handles_requests_junk_busy_unit_and_nul_bytes(env: FakeHostEnv) -> None:
    env.allow_container_lifecycle(is_running=True)
    req_dir = host.shared_dir(env.bridge / "requests")

    # 1. Valid login request.
    (req_dir / "01-login.json").write_text(
        json.dumps({"kind": "login", "provider": "overleaf"}),
        encoding="utf-8",
    )
    # 2. Valid open request (with missing optional fields -> still exactly 3 fields).
    (req_dir / "02-open.json").write_text(
        json.dumps({"kind": "open", "path": "/some/repo"}),
        encoding="utf-8",
    )
    # 3. Unknown kind and unknown provider.
    (req_dir / "03-unknown-kind.json").write_text(
        json.dumps({"kind": "shell", "cmd": "id"}),
        encoding="utf-8",
    )
    (req_dir / "04-unknown-provider.json").write_text(
        json.dumps({"kind": "login", "provider": "evil"}),
        encoding="utf-8",
    )
    # 4. Garbage JSON, real directory, and symlink to an external directory.
    (req_dir / "05-garbage.json").write_text("not-json", encoding="utf-8")
    nested_dir = req_dir / "06-dir"
    nested_dir.mkdir()
    (nested_dir / "inner").write_text("x", encoding="utf-8")
    ext_dir = env.tmp_path / "keep_me"
    ext_dir.mkdir()
    (ext_dir / "safe.txt").write_text("safe", encoding="utf-8")
    (req_dir / "07-symlink").symlink_to(ext_dir)
    # 5. Busy unit for github login.
    (req_dir / "08-busy.json").write_text(
        json.dumps({"kind": "login", "provider": "github"}),
        encoding="utf-8",
    )
    # 6. NUL byte in open field.
    (req_dir / "09-nul.json").write_text(
        json.dumps({"kind": "open", "path": "/bad\x00path", "name": "n"}),
        encoding="utf-8",
    )

    spawned: list[list[str]] = []

    def _systemd_run(
        cmd: list[str], kwargs: dict[str, Any]
    ) -> subprocess.CompletedProcess[str] | None:
        if cmd[0] != "systemd-run":
            return None
        spawned.append(cmd)
        if cmd[-1] == "github":
            return subprocess.CompletedProcess(
                cmd, 1, "", "Unit leafgit-login.service already exists"
            )
        return subprocess.CompletedProcess(cmd, 0, "", "")

    env.add_run_handler(_systemd_run)
    host.bridge()

    # Everything in requests/ was removed, while external symlink target is untouched.
    assert list(req_dir.iterdir()) == []
    assert (ext_dir / "safe.txt").read_text(encoding="utf-8") == "safe"

    # Login request used leafgit-login unit.
    assert [
        "systemd-run",
        "--user",
        "--collect",
        "--quiet",
        "--expand-environment=no",
        "--unit=leafgit-login",
        host.INSTALLED,
        "_login",
        "overleaf",
    ] in spawned

    # Open request used leafgit-open unit with exactly 3 fields after _open.
    open_cmds = [c for c in spawned if "--unit=leafgit-open" in c]
    assert open_cmds == [
        [
            "systemd-run",
            "--user",
            "--collect",
            "--quiet",
            "--expand-environment=no",
            "--unit=leafgit-open",
            host.INSTALLED,
            "_open",
            "/some/repo",
            "",
            "",
        ]
    ]

    # Busy unit set error status for login-github; NUL byte set error status for open-project.
    assert host.get_state("login-github") == "error"
    assert host.get_state("open-project") == "error"


def test_open_project_picker_relative_success_and_errors(env: FakeHostEnv) -> None:
    repo = _init_git_repo(env.home / "paper")
    env.allow_container_lifecycle(is_running=True)

    # 1. Empty path with zenity missing.
    env.binaries["zenity"] = None
    host.open_project("", "", "")
    assert host.get_state("open-project") == "error"
    data = json.loads((env.bridge / "status" / "open-project.json").read_text(encoding="utf-8"))
    assert "zenity is not installed" in data["message"]

    # 2. Empty path with zenity cancelled.
    env.binaries["zenity"] = "/usr/bin/zenity"
    zenity_cmd = [
        "zenity",
        "--file-selection",
        "--directory",
        "--title=Open a project in LeafGit",
    ]
    env.stub_command(zenity_cmd, returncode=1, stdout="")
    host.open_project("", "", "")
    assert host.get_state("open-project") == "error"
    data = json.loads((env.bridge / "status" / "open-project.json").read_text(encoding="utf-8"))
    assert "No folder was chosen" in data["message"]

    # 3. Relative path refused.
    host.open_project("relative/paper", "", "")
    assert host.get_state("open-project") == "error"
    data = json.loads((env.bridge / "status" / "open-project.json").read_text(encoding="utf-8"))
    assert "full path" in data["message"]

    # 4. Picker chooses valid repo -> success status with name and path.
    env.stub_command(zenity_cmd, returncode=0, stdout=f"{repo}\n")
    env.stub_command(
        [
            "podman",
            "exec",
            "leafgit",
            "lgit",
            "project",
            "add",
            "--overleaf-id",
            "id42",
            "--",
            "my-paper",
            str(repo.resolve()),
        ],
        returncode=0,
    )
    host.open_project("", "my-paper", "id42")
    data = json.loads((env.bridge / "status" / "open-project.json").read_text(encoding="utf-8"))
    assert data["state"] == "success"
    assert data["name"] == "my-paper"
    assert data["path"] == str(repo.resolve())


# ---------------------------------------------------------------------------
# read_cookies() and login()
# ---------------------------------------------------------------------------


def test_read_cookies_wal_open_filtering_expiry_and_errors(env: FakeHostEnv) -> None:
    # Missing DB -> [].
    assert host.read_cookies("overleaf") == []

    # Corrupt DB -> [].
    env.firefox_profile.mkdir(parents=True, exist_ok=True)
    db_path = env.firefox_profile / "cookies.sqlite"
    db_path.write_bytes(b"not a sqlite database")
    assert host.read_cookies("overleaf") == []
    db_path.unlink()

    # Real WAL-mode DB with writer still open.
    rows = [
        # Overleaf valid (seconds expiry) + valid www (ms expiry)
        ("overleaf_session2", "ol-sec", ".overleaf.com", "/", 1800000000, 1, 1, ""),
        ("overleaf_session2", "ol-www", "www.overleaf.com", "/", 1800000000000, 1, 0, ""),
        # Overleaf excluded: wrong name, evil hosts, container tab
        ("other_cookie", "nope", "www.overleaf.com", "/", 1800000000, 1, 1, ""),
        ("overleaf_session2", "evil1", "evil-overleaf.com", "/", 1800000000, 1, 1, ""),
        ("overleaf_session2", "evil2", "overleaf.com.evil.com", "/", 1800000000, 1, 1, ""),
        ("overleaf_session2", "tab", ".overleaf.com", "/", 1800000000, 1, 1, "^userContextId=1"),
        # NotebookLM valid (google.com + subdomain, ms and s expiry)
        ("SID", "g-sid", ".google.com", "/", 1800000000000, 1, 0, ""),
        ("__Secure-1PSIDTS", "g-ts", "notebooklm.google.com", "/", 1800000000, 1, 1, ""),
        # NotebookLM excluded: evil hosts and container tab
        ("SID", "evil-g1", "notgoogle.com", "/", 1800000000, 1, 1, ""),
        ("SID", "evil-g2", "google.com.evil.com", "/", 1800000000, 1, 1, ""),
        ("SID", "tab-g", ".google.com", "/", 1800000000, 1, 1, "^userContextId=2"),
    ]
    writer = _create_cookie_db(db_path, rows, wal_open=True)
    assert writer is not None
    try:
        assert (env.firefox_profile / "cookies.sqlite-wal").exists()

        ol_cookies = host.read_cookies("overleaf")
        assert {
            (c["value"], c["domain"], c["expires"], c["secure"], c["httpOnly"]) for c in ol_cookies
        } == {
            ("ol-sec", ".overleaf.com", 1800000000, True, True),
            ("ol-www", "www.overleaf.com", 1800000000, True, False),
        }

        nlm_cookies = host.read_cookies("notebooklm")
        assert {(c["name"], c["value"], c["expires"]) for c in nlm_cookies} == {
            ("SID", "g-sid", 1800000000),
            ("__Secure-1PSIDTS", "g-ts", 1800000000),
        }
    finally:
        writer.close()


def test_login_preconditions_missing_firefox_and_display(env: FakeHostEnv) -> None:
    # No Firefox installed.
    env.binaries["firefox"] = None
    host.login("overleaf")
    assert host.get_state("login-overleaf") == "error"
    data = json.loads((env.bridge / "status" / "login-overleaf.json").read_text(encoding="utf-8"))
    assert "Firefox is not installed" in data["message"]

    # Firefox present, but neither DISPLAY nor WAYLAND_DISPLAY set.
    env.binaries["firefox"] = "/usr/bin/firefox"
    host.login("overleaf")
    assert host.get_state("login-overleaf") == "error"
    data = json.loads((env.bridge / "status" / "login-overleaf.json").read_text(encoding="utf-8"))
    assert "No desktop session" in data["message"]


def test_login_overleaf_dedupes_cookies_keeps_values_off_argv_and_kills_hung_firefox(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.binaries["firefox"] = "/usr/bin/firefox"
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    firefox = FakePopen(poll_results=[None], wait_timeout=True)
    env.popen_handler = lambda cmd, kwargs: firefox

    db_path = env.firefox_profile / "cookies.sqlite"
    secret_v1 = "SUPER_SECRET_COOKIE_V1"
    secret_v2 = "SUPER_SECRET_COOKIE_V2"

    # Start with v1 cookie; first import-browser fails, second poll has identical cookies
    # (must NOT be sent again!), third poll updates cookie to v2 and import-browser succeeds.
    _create_cookie_db(
        db_path,
        [("overleaf_session2", secret_v1, ".overleaf.com", "/", 1800000000, 1, 1, "")],
    )

    sent_payloads: list[list[dict[str, Any]]] = []

    def _import_handler(
        cmd: list[str], kwargs: dict[str, Any]
    ) -> subprocess.CompletedProcess[str] | None:
        if cmd == ["podman", "exec", "-i", "leafgit", "lgit", "auth", "import-browser", "overleaf"]:
            payload = json.loads(kwargs["input"])
            sent_payloads.append(payload)
            rc = 0 if payload[0]["value"] == secret_v2 else 1
            return subprocess.CompletedProcess(cmd, rc, "", "")
        return None

    env.add_run_handler(_import_handler)

    def _update_cookie_on_second_sleep(_seconds: float) -> None:
        if len(env.sleep_calls) == 2:
            db_path.unlink()
            _create_cookie_db(
                db_path,
                [("overleaf_session2", secret_v2, ".overleaf.com", "/", 1800000000, 1, 1, "")],
            )

    env.sleep_hook = _update_cookie_on_second_sleep

    host.login("overleaf")

    assert (env.firefox_profile / "user.js").read_text(encoding="utf-8") == host.FIREFOX_PREFS
    assert env.popen_calls[0][0] == [
        "/usr/bin/firefox",
        "--new-instance",
        "--profile",
        str(env.firefox_profile),
        host.LOGIN_URLS["overleaf"],
    ]
    # v1 was sent only ONCE despite two iterations seeing v1; v2 succeeded.
    assert [p[0]["value"] for p in sent_payloads] == [secret_v1, secret_v2]
    assert host.get_state("login-overleaf") == "waiting"

    # Cookie secrets must never appear in any argv of run() or Popen().
    for argv, _ in env.run_calls + env.popen_calls:
        joined = " ".join(argv)
        assert secret_v1 not in joined
        assert secret_v2 not in joined

    # Hung Firefox was terminated, waited on, and then killed.
    assert firefox.terminated is True
    assert firefox.wait_timeouts_passed == [10]
    assert firefox.killed is True


def test_login_notebooklm_waits_for_complete_cookies(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.binaries["firefox"] = "/usr/bin/firefox"
    monkeypatch.setenv("DISPLAY", ":0")

    firefox = FakePopen(poll_results=[None])
    env.popen_handler = lambda cmd, kwargs: firefox

    db_path = env.firefox_profile / "cookies.sqlite"
    # Initially only SID is present (incomplete: missing __Secure-1PSIDTS).
    _create_cookie_db(
        db_path,
        [("SID", "SECRET_SID_VAL", ".google.com", "/", 1800000000, 1, 0, "")],
    )

    sent: list[list[dict[str, Any]]] = []

    def _import_nlm(
        cmd: list[str], kwargs: dict[str, Any]
    ) -> subprocess.CompletedProcess[str] | None:
        if cmd == [
            "podman",
            "exec",
            "-i",
            "leafgit",
            "lgit",
            "auth",
            "import-browser",
            "notebooklm",
        ]:
            sent.append(json.loads(kwargs["input"]))
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return None

    env.add_run_handler(_import_nlm)

    def _add_second_cookie(_seconds: float) -> None:
        if len(env.sleep_calls) == 1:
            db_path.unlink()
            _create_cookie_db(
                db_path,
                [
                    ("SID", "SECRET_SID_VAL", ".google.com", "/", 1800000000, 1, 0, ""),
                    (
                        "__Secure-1PSIDTS",
                        "SECRET_PSIDTS_VAL",
                        ".google.com",
                        "/",
                        1800000000,
                        1,
                        1,
                        "",
                    ),
                ],
            )

    env.sleep_hook = _add_second_cookie
    host.login("notebooklm")

    assert len(sent) == 1
    assert {c["name"] for c in sent[0]} == {"SID", "__Secure-1PSIDTS"}
    for argv, _ in env.run_calls + env.popen_calls:
        joined = " ".join(argv)
        assert "SECRET_SID_VAL" not in joined
        assert "SECRET_PSIDTS_VAL" not in joined


def test_login_window_closed_early_and_timeout(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.binaries["firefox"] = "/usr/bin/firefox"
    monkeypatch.setenv("DISPLAY", ":0")

    # Window closed immediately -> error status.
    closed_ff = FakePopen(poll_results=[0])
    env.popen_handler = lambda cmd, kwargs: closed_ff
    host.login("notebooklm")
    assert host.get_state("login-notebooklm") == "error"
    assert closed_ff.terminated is True
    assert closed_ff.killed is False

    # Timeout -> error status.
    monkeypatch.setattr(host, "LOGIN_TIMEOUT", 0.0)
    open_ff = FakePopen(poll_results=[None])
    env.popen_handler = lambda cmd, kwargs: open_ff
    host.login("overleaf")
    assert host.get_state("login-overleaf") == "error"


def test_login_github_waits_on_status_and_tolerates_closed_window(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.binaries["firefox"] = "/usr/bin/firefox"
    monkeypatch.setenv("DISPLAY", ":0")

    # 1. Container sets login-github status to "success" after one sleep.
    host.set_status("login-github", "waiting", "Enter device code ABCD-1234")
    ff1 = FakePopen(poll_results=[None])
    env.popen_handler = lambda cmd, kwargs: ff1

    def _finish_github(_seconds: float) -> None:
        host.set_status("login-github", "success", "Signed in to GitHub")

    env.sleep_hook = _finish_github
    host.login("github")
    assert host.get_state("login-github") == "success"
    assert ff1.terminated is True

    # 2. User closes Firefox early -> tolerated, status remains "waiting" (not set to error).
    env.sleep_hook = None
    host.set_status("login-github", "waiting", "Enter device code EFGH-5678")
    ff2 = FakePopen(poll_results=[0])
    env.popen_handler = lambda cmd, kwargs: ff2
    host.login("github")
    assert host.get_state("login-github") == "waiting"


# ---------------------------------------------------------------------------
# dispatch() and main()
# ---------------------------------------------------------------------------


def test_main_toolbox_exec_from_toolbox_restore_and_host_error(
    env: FakeHostEnv,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    work_dir = env.home / "cwd_dir"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)

    # Inside Toolbx -> execs flatpak-spawn with --from-toolbox.
    env.toolbox_marker.parent.mkdir(parents=True, exist_ok=True)
    env.toolbox_marker.write_text("", encoding="utf-8")
    with pytest.raises(ExecIntercepted) as exc_info:
        host.main(["/usr/bin/lgit", "status", "--short"])
    assert exc_info.value.file == "flatpak-spawn"
    assert exc_info.value.argv == [
        "flatpak-spawn",
        "--host",
        "--directory=/",
        host.INSTALLED,
        "--from-toolbox",
        "lgit",
        str(work_dir),
        "status",
        "--short",
    ]

    # On host with --from-toolbox -> restores prog, cwd, and args.
    env.toolbox_marker.unlink()
    other_repo = _init_git_repo(env.home / "toolbox_repo")
    host.save_registered([str(other_repo.resolve())])
    host.write_mounts()
    env.allow_container_lifecycle(is_running=True)
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(False))
    with pytest.raises(ExecIntercepted) as exc_info:
        host.main(
            [
                "/usr/bin/leafgit",
                "--from-toolbox",
                "lgit",
                str(other_repo.resolve()),
                "status",
            ]
        )
    assert exc_info.value.file == "podman"
    assert exc_info.value.argv == [
        "podman",
        "exec",
        "-i",
        "-w",
        str(other_repo.resolve()),
        "leafgit",
        "lgit",
        "status",
    ]

    # HostError -> exit code 1 and message on stderr.
    rc = host.main(["/usr/bin/leafgit", "unregister", str(work_dir)])
    assert rc == 1
    assert "leafgit:" in capsys.readouterr().err


def test_dispatch_routing_for_leafgit_and_lgit(
    env: FakeHostEnv,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _init_git_repo(env.home / "paper")
    env.allow_container_lifecycle(is_running=True)
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(False))

    # leafgit status -> container status on host.
    env.stub_command(
        ["systemctl", "--user", "is-active", "leafgit.service"],
        returncode=0,
        stdout="active\n",
    )
    assert host.main(["leafgit", "status"]) == 0
    assert "Container: active" in capsys.readouterr().out

    # lgit status -> forwarded to container.
    with pytest.raises(ExecIntercepted) as exc_info:
        host.main(["lgit", "status"])
    assert exc_info.value.argv == ["podman", "exec", "-i", "leafgit", "lgit", "status"]

    # leafgit -- status -> forwards `status`.
    with pytest.raises(ExecIntercepted) as exc_info:
        host.main(["leafgit", "--", "status"])
    assert exc_info.value.argv == ["podman", "exec", "-i", "leafgit", "lgit", "status"]

    # leafgit logs -f -> execs podman logs -f leafgit.
    with pytest.raises(ExecIntercepted) as exc_info:
        host.main(["leafgit", "logs", "-f"])
    assert exc_info.value.argv == ["podman", "logs", "-f", "leafgit"]

    # leafgit help -> prints module docstring.
    assert host.main(["leafgit", "--help"]) == 0
    assert "LeafGit on the host" in capsys.readouterr().out

    # register and unregister work under BOTH leafgit and lgit (empty Overleaf ID -> local_only).
    add_cmd = [
        "podman",
        "exec",
        "leafgit",
        "lgit",
        "project",
        "add",
        "--overleaf-id",
        "local_only",
        "--",
        "paper",
        str(repo.resolve()),
    ]
    env.stub_command(add_cmd, returncode=0)
    for prog in ("leafgit", "lgit"):
        assert host.main([prog, "register", str(repo)]) == 0
        assert "Registered 'paper'" in capsys.readouterr().out
        assert host.main([prog, "unregister", str(repo)]) == 0
        assert "is no longer visible to LeafGit" in capsys.readouterr().out

    # Internal dispatchers: _login and _open.
    env.binaries["firefox"] = None
    assert host.main(["leafgit", "_login", "overleaf"]) == 0
    assert host.get_state("login-overleaf") == "error"

    assert host.main(["leafgit", "_open", "rel/path", "", ""]) == 0
    assert host.get_state("open-project") == "error"


def test_dispatch_bootstrap_requires_mounted_cwd(
    env: FakeHostEnv,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    unmounted = env.home / "unmounted"
    unmounted.mkdir()
    mounted_repo = _init_git_repo(env.home / "mounted_paper")
    env.allow_container_lifecycle(is_running=True)
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(False))

    # When cwd is not mounted, bootstrap fails with HostError under both leafgit and lgit.
    monkeypatch.chdir(unmounted)
    for prog in ("leafgit", "lgit"):
        with pytest.raises(host.HostError, match="Clone the repo on the host"):
            host.dispatch(prog, ["bootstrap"], unmounted)
        assert host.main([prog, "bootstrap"]) == 1
        assert "Clone the repo on the host" in capsys.readouterr().err

    # When cwd IS mounted, bootstrap is forwarded under both leafgit and lgit.
    host.save_registered([str(mounted_repo.resolve())])
    host.write_mounts()
    monkeypatch.chdir(mounted_repo)
    for prog in ("leafgit", "lgit"):
        with pytest.raises(ExecIntercepted) as exc_info:
            host.dispatch(prog, ["bootstrap", "--paper"], mounted_repo.resolve())
        assert exc_info.value.argv == [
            "podman",
            "exec",
            "-i",
            "-w",
            str(mounted_repo.resolve()),
            "leafgit",
            "lgit",
            "bootstrap",
            "--paper",
        ]


# ---------------------------------------------------------------------------
# What a compromised container must not be able to do
# ---------------------------------------------------------------------------


def test_worktree_redirected_to_another_repo_is_refused(env: FakeHostEnv) -> None:
    main = _init_git_repo(env.home / "main")
    paper = _add_git_worktree(main, env.home / "paper", "paper-wt")
    victim = _init_git_repo(env.home / "victim")
    _add_git_worktree(victim, env.home / "victim-wt", "victim-wt")
    assert host.mounts_for(paper) == [paper, main / ".git"]

    stolen = victim / ".git" / "worktrees" / "victim-wt"
    (paper / ".git").write_text(f"gitdir: {stolen}\n", encoding="utf-8")
    with pytest.raises(host.HostError, match="only normal Git repositories and worktrees"):
        host.mounts_for(paper)


def test_mount_list_cannot_be_written_by_the_container(env: FakeHostEnv) -> None:
    victim = _init_git_repo(env.home / "victim")
    env.config.mkdir(parents=True)
    (env.config / "projects.json").write_text(
        json.dumps({"mounts": [str(victim)]}), encoding="utf-8"
    )
    host.write_mounts()
    assert str(victim) not in env.dropin.read_text(encoding="utf-8")


def test_registered_folder_replaced_by_a_link_is_not_followed(env: FakeHostEnv) -> None:
    victim = _init_git_repo(env.home / "victim")
    nested = env.home / "nested"
    nested.symlink_to(victim)
    host.save_registered([str(nested)])
    host.write_mounts()
    assert str(victim) not in env.dropin.read_text(encoding="utf-8")


def test_path_from_the_container_needs_a_yes_on_the_host(env: FakeHostEnv) -> None:
    repo = _init_git_repo(env.home / "paper")
    env.allow_container_lifecycle(is_running=True)

    # No dialog possible: nothing is mounted.
    env.binaries["zenity"] = None
    host.open_project(str(repo), "", "")
    assert host.get_state("open-project") == "error"
    assert host.registered() == []

    # The user says no, or the dialog cannot be shown.
    env.binaries["zenity"] = "/usr/bin/zenity"
    question = [
        "zenity",
        "--question",
        "--no-markup",
        "--default-cancel",
        "--title=Open a project in LeafGit",
        f"--text=Let LeafGit read and change these folders?\n\n{repo}",
    ]
    env.stub_command(question, returncode=1)
    host.open_project(str(repo), "", "")
    assert host.get_state("open-project") == "error"
    assert host.registered() == []
    assert not env.dropin.exists()

    # The user agrees: the same question, answered yes, mounts the repo.
    env.stub_command(question, returncode=0)
    add = ["podman", "exec", "leafgit", "lgit", "project", "add", "--overleaf-id", "local_only"]
    env.stub_command([*add, "--", "paper", str(repo)], returncode=0)
    host.open_project(str(repo), "", "")
    assert host.get_state("open-project") == "success"
    assert host.registered() == [str(repo)]


def test_folder_that_changes_while_the_user_decides_is_refused(env: FakeHostEnv) -> None:
    repo = _init_git_repo(env.home / "paper")
    with pytest.raises(host.HostError, match="changed"):
        host.register(repo, "", "", expected=env.home / "other")
    assert host.registered() == []


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------

_RPM_Q = ["rpm", "-q", "--qf", "%{VERSION}", "leafgit"]


class _Release(FakeResponse):
    def __init__(self, body: Any) -> None:
        self.body = body

    def read(self, _limit: int = -1) -> bytes:
        return json.dumps(self.body).encode()


def _release(env: FakeHostEnv, tag: str = "v1.7.1", installed: str = "1.7.0") -> None:
    env.allow_container_lifecycle(is_running=True)
    body = {"tag_name": tag, "html_url": "https://github.com/Duy-Huan/leafgit/releases/x"}
    env.urlopen_handler = lambda url, timeout: (
        _Release(body) if url == host.RELEASE_API else FakeResponse()
    )
    env.stub_command(_RPM_Q, returncode=0 if installed else 1, stdout=installed)


def _status(env: FakeHostEnv, key: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((env.bridge / "status" / f"{key}.json").read_text())
    return data


@pytest.mark.parametrize(
    ("tag", "installed", "available"),
    [
        ("v1.7.1", "1.7.0", True),
        ("v1.7.0", "1.7.0", False),
        ("v1.6.9", "1.7.0", False),
        ("v1.7.1", "", False),
    ],
)
def test_update_check_records_what_exists(
    env: FakeHostEnv, tag: str, installed: str, available: bool
) -> None:
    _release(env, tag, installed)
    assert host.update_check() is available
    data = _status(env, "version")
    assert (data["available"], data["latest"], data["current"]) == (available, tag[1:], installed)


@pytest.mark.parametrize("body", [["nonsense"], {"tag_name": "nightly"}])
def test_update_check_reports_a_bad_answer(env: FakeHostEnv, body: Any) -> None:
    env.stub_command(_RPM_Q, stdout="1.7.0")
    env.urlopen_handler = lambda url, timeout: _Release(body)
    assert host.update_check() is False
    assert _status(env, "version")["state"] == "error"


def test_update_installs_in_order_and_finishes_with_the_new_program(env: FakeHostEnv) -> None:
    _release(env)
    env.stub_command(["podman", "pull", f"{host.IMAGE}:1.7.1"])
    env.stub_command(["pkexec", host.UPDATE_HELPER])
    env.stub_command([host.INSTALLED, "_update-finish", "1.7.0"])
    host.update()
    done = [c[0] for c, _ in env.run_calls if c[0] in ("podman", "pkexec", host.INSTALLED)]
    assert done == ["podman", "pkexec", host.INSTALLED]


@pytest.mark.parametrize(
    ("step", "code", "message"),
    [
        ("pull", 1, "podman pull"),
        ("pkexec", 126, "Not authorized"),
        ("pkexec", 1, "bad checksum"),
        ("finish", 1, "did not restart"),
    ],
)
def test_update_failures_are_reported(env: FakeHostEnv, step: str, code: int, message: str) -> None:
    _release(env)
    codes = {"pull": 0, "pkexec": 0, "finish": 0, step: code}
    env.stub_command(["podman", "pull", f"{host.IMAGE}:1.7.1"], returncode=codes["pull"])
    env.stub_command(
        ["pkexec", host.UPDATE_HELPER],
        returncode=codes["pkexec"],
        stderr="bad checksum" if code == 1 else "",
    )
    env.stub_command([host.INSTALLED, "_update-finish", "1.7.0"], returncode=codes["finish"])
    with pytest.raises(host.HostError, match=message):
        host.update()
    assert _status(env, "update")["state"] == "error"
    if step == "pull":  # nothing is installed without the image
        assert not any(c[0] == "pkexec" for c, _ in env.run_calls)


def test_update_with_nothing_newer_or_without_the_rpm(env: FakeHostEnv) -> None:
    _release(env, "v1.7.0")
    host.update()
    assert "already the newest" in _status(env, "update")["message"]
    env.stub_command(_RPM_Q, returncode=1)
    with pytest.raises(host.HostError, match="not installed from its RPM"):
        host.update()


def test_update_finish_restarts_and_refreshes_installed_skills(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    _release(env, "v1.7.1", "1.7.1")
    installer = env.tmp_path / "install-global-skills.sh"
    installer.write_text("")
    monkeypatch.setattr(host, "SKILLS_INSTALLER", installer)
    env.stub_command([str(installer)], returncode=1)

    host.update_finish("1.7.0")  # skills were never installed: left alone
    assert _status(env, "update")["message"] == "Updated to 1.7.1."
    assert not any(c == [str(installer)] for c, _ in env.run_calls)

    (env.home / ".agents/global-skills").mkdir(parents=True)
    host.update_finish("1.7.0")
    assert "not linked" in _status(env, "update")["message"]
    assert ["systemctl", "--user", "restart", "leafgit.service"] in [c for c, _ in env.run_calls]


def test_update_finish_says_how_to_go_back(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    _release(env, "v1.7.1", "1.7.1")

    def broken() -> None:
        raise host.HostError("LeafGit did not become ready.")

    monkeypatch.setattr(host, "wait_ready", broken)
    with pytest.raises(host.HostError, match="dnf downgrade .*v1.7.0/leafgit-1.7.0-1.noarch.rpm"):
        host.update_finish("1.7.0")


def test_update_requests_carry_nothing_from_the_container(env: FakeHostEnv) -> None:
    _release(env)
    requests = host.shared_dir(env.bridge / "requests")
    (requests / "1.json").write_text(json.dumps({"kind": "update-check", "version": "9.9.9"}))
    (requests / "2.json").write_text(json.dumps({"kind": "update", "url": "http://evil"}))
    started: list[tuple[str, ...]] = []
    env.add_run_handler(
        lambda cmd, kw: (
            started.append(tuple(cmd)) or subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[0] == "systemd-run"
            else None
        )
    )
    host.bridge()
    assert _status(env, "version")["latest"] == "1.7.1"
    assert [cmd[-2:] for cmd in started] == [(host.INSTALLED, "_update")]


def test_dispatch_update_commands(env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(host, "update_finish", seen.append)
    host.dispatch("leafgit", ["_update-finish", "1.7.0"], env.home)
    assert seen == ["1.7.0"]
    with pytest.raises(host.HostError, match="Unexpected version"):
        host.dispatch("leafgit", ["_update-finish", "x; rm"], env.home)


def _running_image(env: FakeHostEnv, image: str) -> None:
    env.stub_command(
        ["podman", "inspect", "leafgit", "--format", "{{.ImageName}}"], stdout=f"{image}\n"
    )


def test_up_restarts_a_container_left_on_the_previous_version(env: FakeHostEnv) -> None:
    _release(env, installed="1.7.1")
    _running_image(env, f"{host.IMAGE}:1.7.1")
    host.up()
    restart = ["systemctl", "--user", "restart", "leafgit.service"]
    env.run_calls.clear()
    host.up()  # same version, same mounts: left alone
    assert restart not in [c for c, _ in env.run_calls]

    _running_image(env, f"{host.IMAGE}:1.7.0")
    host.up()
    assert restart in [c for c, _ in env.run_calls]


def test_update_during_a_long_sync_does_not_suggest_a_downgrade(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    _release(env, "v1.7.1", "1.7.1")

    @contextlib.contextmanager
    def busy() -> Any:
        raise host.SyncBusy("A sync is still running; try again later.")
        yield

    monkeypatch.setattr(host, "no_sync", busy)
    with pytest.raises(host.HostError) as caught:
        host.update_finish("1.7.0")
    assert "is installed" in str(caught.value) and "leafgit up" in str(caught.value)
    assert "downgrade" not in str(caught.value)


def test_update_again_finishes_a_switch_that_did_not_happen(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    _release(env, "v1.7.1", "1.7.1")
    _running_image(env, f"{host.IMAGE}:1.7.0")
    seen: list[str] = []
    monkeypatch.setattr(host, "update_finish", seen.append)
    host.update()
    assert seen == ["1.7.0"]


# ---------------------------------------------------------------------------
# uninstall
# ---------------------------------------------------------------------------


def _uninstallable(env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    env.allow_container_lifecycle(is_running=True)
    repo = _init_git_repo(env.home / "paper")
    host.save_registered([str(repo)])
    host.start()
    installer = env.tmp_path / "install-global-skills.sh"
    installer.write_text("")
    monkeypatch.setattr(host, "SKILLS_INSTALLER", installer)
    env.stub_command([str(installer), "--uninstall"])
    images = ["podman", "images", "--format", "{{.Repository}}:{{.Tag}}", host.IMAGE]
    env.stub_command(images, stdout=f"{host.IMAGE}:1.7.0\n{host.IMAGE}:1.7.1\n")
    env.stub_command(["podman", "rmi", f"{host.IMAGE}:1.7.0"])
    env.stub_command(["podman", "rmi", f"{host.IMAGE}:1.7.1"], returncode=1)
    return repo, installer


def test_uninstall_keeps_settings_and_repos(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, installer = _uninstallable(env, monkeypatch)
    host.dispatch("leafgit", ["uninstall", "--yes"], env.home)
    calls = [c for c, _ in env.run_calls]
    assert [str(installer), "--uninstall"] in calls
    assert ["podman", "rmi", f"{host.IMAGE}:1.7.0"] in calls
    assert not env.dropin.exists()
    assert env.config.is_dir() and host.MOUNT_LIST.is_file() and (repo / ".git").is_dir()
    out = capsys.readouterr()
    assert "dnf remove leafgit" in out.out and "Kept the image" in out.err


@pytest.mark.parametrize("ours", [True, False])
def test_uninstall_purge_removes_only_what_leafgit_made(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch, ours: bool
) -> None:
    session = env.home / ".config/overleaf-cli"
    if not ours:
        session.mkdir(parents=True)  # the user's own overleaf-cli, there before LeafGit
    repo, _ = _uninstallable(env, monkeypatch)
    host.uninstall(purge=True, assume_yes=True)
    assert not env.config.exists() and not host.MOUNT_LIST.parent.exists()
    assert session.exists() is not ours
    assert (repo / ".git").is_dir()


def test_uninstall_purge_does_not_follow_a_linked_folder(
    env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    _uninstallable(env, monkeypatch)
    elsewhere = env.tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep").write_text("x")
    shutil.rmtree(host.MOUNT_LIST.parent)
    host.MOUNT_LIST.parent.symlink_to(elsewhere)
    host.uninstall(purge=True, assume_yes=True)
    assert (elsewhere / "keep").is_file() and not host.MOUNT_LIST.parent.is_symlink()


def test_uninstall_asks_first(env: FakeHostEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(False))
    with pytest.raises(host.HostError, match="in a terminal"):
        host.uninstall(purge=False, assume_yes=False)
    monkeypatch.setattr(host.sys, "stdin", FakeTTY(True))
    asked: list[str] = []
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or "no")
    with pytest.raises(host.HostError, match="Nothing was removed"):
        host.uninstall(purge=True, assume_yes=False)
    assert "ALL settings" in asked[0]
    assert env.run_calls == []
