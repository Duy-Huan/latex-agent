"""Random sequences of edits on both sides and syncs: nothing may be lost without a report.

A stateful fake stands in for Overleaf. Every edit writes a token that nothing else holds, so
"was something silently overwritten or deleted" becomes "is a token that must survive gone".
Fixed seeds keep the sequences repeatable.
"""

from __future__ import annotations

import random
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

from leafgit.event_bus import EventBus
from leafgit.overleaf_wrapper import (
    TEXT_SUFFIXES,
    OverleafClient,
    is_ignored_path,
    is_local_only,
)
from leafgit.sync_engine import SyncEngine

TOKEN = re.compile(rb"TOK\d+x\d+")
TRACKED = ["main.tex", "refs.bib", "sections/a.tex", "sections/b.tex", "images/fig.png"]
PRIVATE = ["others/data.csv", "AGENT.md"]  # never sent, never touched by a sync
WITHHELD = ["scratch.tex", "notes/draft.tex"]  # untracked and listed in .gitignore
BASE = "".join(f"line {i}\n" for i in range(14))


class FakeOverleaf:
    """The parts of OverleafClient that SyncEngine uses, over a dict of what the project holds."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = dict(files)
        self.stale: list[str] = []
        self.skipped: list[str] = []
        self.too_large: list[str] = []

    def list_files(self, project_id: str) -> list[dict[str, str]]:
        return [{"id": rel, "path": rel, "type": "doc"} for rel in sorted(self.files)]

    def pull(self, project_id: str, dest: Path, mirror: bool = True) -> list[str]:
        for rel, data in self.files.items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(data)
        if mirror:
            for path in sorted(dest.rglob("*")):
                rel = path.relative_to(dest).as_posix()
                keep = is_ignored_path(rel) or is_local_only(rel) or rel in self.files
                if path.is_file() and not keep:
                    path.unlink()
        return sorted(self.files)

    def push(
        self,
        project_id: str,
        src: Path,
        files: list[str],
        mirror: bool = True,
        expected: dict[str, bytes] | None = None,
        **_: Any,
    ) -> list[str]:
        self.stale, self.skipped, self.too_large = [], [], []
        sent: list[str] = []
        for rel in files:
            is_text = Path(rel).suffix.lower() in TEXT_SUFFIXES
            if is_text and expected is not None:
                there = self.files.get(rel)
                if (there is not None and expected.get(rel) != there) or (
                    there is None and rel in expected
                ):
                    self.stale.append(rel)  # edited or deleted there since the download
                    continue
            self.files[rel] = (src / rel).read_bytes()
            sent.append(rel)
        return sent

    def _run(self, args: list[str]) -> str:
        assert args[0] in {"delete-doc", "delete-file"}
        self.files.pop(args[2], None)
        return ""


def _tree(root: Path) -> dict[str, bytes]:
    skip = {".git", ".leafgit"}
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not skip & set(path.relative_to(root).parts)
    }


def _tokens(*blobs: bytes) -> set[bytes]:
    return {t for blob in blobs for t in TOKEN.findall(blob)}


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _insert(data: bytes, token: str, rng: random.Random) -> bytes:
    lines = data.decode("utf-8", errors="replace").splitlines(keepends=True)
    lines.insert(rng.randint(0, len(lines)), f"{token}\n")
    return "".join(lines).encode("utf-8")


class Sequence:
    """One run: the two sides, the engine, and the tokens that must not vanish."""

    def __init__(self, repo: Path, config_dir: Path, seed: int) -> None:
        self.repo, self.rng, self.seed, self.step = repo, random.Random(seed), seed, 0
        (repo / ".gitignore").write_text("scratch.tex\nnotes/\n.leafgit/\n", encoding="utf-8")
        for rel in ("main.tex", "refs.bib", "sections/a.tex", *PRIVATE):
            _write(repo / rel, BASE.encode())
        _write(repo / "images/fig.png", b"\x89PNG base")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)
        tracked_text = ("main.tex", "refs.bib", "sections/a.tex")
        remote = {rel: (repo / rel).read_bytes() for rel in (*tracked_text, "images/fig.png")}
        self.remote = FakeOverleaf(remote)
        self.engine = SyncEngine(
            repo,
            "ol_123",
            "p",
            cast(OverleafClient, self.remote),
            EventBus(config_dir=config_dir),
        )
        self.protected: set[bytes] = set()
        self.local_only = {rel: BASE.encode() for rel in PRIVATE}
        for rel in WITHHELD:
            _write(repo / rel, b"private\n")
        self.withheld = {rel: b"private\n" for rel in WITHHELD}
        self.engine.sync_bidirectional(push_github=False)

    # --- what the user does, on either side ---------------------------------------------
    def token(self) -> str:
        self.step += 1
        return f"TOK{self.seed}x{self.step}"

    def edit(self, side: str) -> None:
        tree = _tree(self.repo) if side == "local" else dict(self.remote.files)
        names = [r for r in TRACKED if r in tree]
        if not names:
            return
        rel, token = self.rng.choice(names), self.token()
        if rel.endswith(".png"):
            data = tree[rel] + token.encode()
        else:
            data = _insert(tree[rel], token, self.rng)
        if side == "local":
            _write(self.repo / rel, data)
        else:
            self.remote.files[rel] = data
        self.protected.add(token.encode())

    def add(self, side: str) -> None:
        tree = _tree(self.repo) if side == "local" else self.remote.files
        free = [r for r in TRACKED if r not in tree]
        if not free:
            return
        rel, token = self.rng.choice(free), self.token()
        data = f"{token}\n{BASE}".encode()
        if side == "local":
            _write(self.repo / rel, data)
        else:
            self.remote.files[rel] = data
        self.protected.add(token.encode())

    def delete(self, side: str) -> None:
        mine = _tree(self.repo) if side == "local" else dict(self.remote.files)
        other = dict(self.remote.files) if side == "local" else _tree(self.repo)
        names = [r for r in TRACKED if r in mine]
        if not names or (side == "remote" and len(mine) < 2):  # Overleaf refuses to go empty
            return
        rel = self.rng.choice(names)
        # What the user removes together with the file was theirs to remove; what only the
        # other side holds (an edit nobody has seen here) must still survive.
        self.protected -= _tokens(mine[rel])
        if side == "local":
            (self.repo / rel).unlink()
        else:
            del self.remote.files[rel]
        del other  # only the removed side's tokens leave the protected set

    def edit_local_only(self) -> None:
        rel = self.rng.choice([*PRIVATE, *WITHHELD])
        data = f"mine {self.token()}\n".encode()
        _write(self.repo / rel, data)
        (self.local_only if rel in PRIVATE else self.withheld)[rel] = data

    # --- what the engine does, and what must hold afterwards ----------------------------
    def snapshot(self) -> tuple[dict[str, bytes], dict[str, bytes]]:
        return _tree(self.repo), dict(self.remote.files)

    def check(self, where: str) -> None:
        local, remote = self.snapshot()
        alive = _tokens(*local.values(), *remote.values())
        lost = self.protected - alive
        assert not lost, f"seed {self.seed} {where}: tokens lost {sorted(lost)}"
        for rel, data in {**self.local_only, **self.withheld}.items():
            assert local.get(rel) == data, f"seed {self.seed} {where}: {rel} changed or deleted"
        for rel in remote:
            assert not is_ignored_path(rel), f"seed {self.seed} {where}: {rel} was sent"
            assert rel not in WITHHELD and not rel.startswith("notes/"), (
                f"seed {self.seed} {where}: ignored {rel} was sent"
            )

    def sync(self) -> None:
        report = self.engine.sync_bidirectional(push_github=False)
        self.check(f"after sync ({report.status})")
        before = self.snapshot()
        again = self.engine.sync_bidirectional(push_github=False)
        assert self.snapshot() == before, f"seed {self.seed}: a second sync changed things"
        assert again.status == report.status, f"seed {self.seed}: {report.status} -> {again.status}"

    def push(self) -> None:
        self.engine.mirror_push()
        self.check("after mirror_push")
        before = self.snapshot()
        self.engine.mirror_push()
        assert self.snapshot() == before, f"seed {self.seed}: a second push changed things"

    def pull(self) -> None:
        """A deliberate overwrite of this side: what only lived here is the user's to lose."""
        self.engine.mirror_pull()
        local, remote = self.snapshot()
        self.protected &= _tokens(*local.values(), *remote.values())
        self.check("after mirror_pull")
        for rel, data in remote.items():
            assert local.get(rel) == data, f"seed {self.seed}: {rel} differs after mirror_pull"


@pytest.mark.parametrize("seed", range(24))
def test_random_edits_and_syncs_never_lose_anything_unreported(
    sample_git_repo: Path, config_dir: Path, seed: int
) -> None:
    run = Sequence(sample_git_repo, config_dir, seed)
    actions: list[tuple[Callable[..., None], tuple[str, ...]]] = [
        (run.edit, ("local",)),
        (run.edit, ("remote",)),
        (run.add, ("local",)),
        (run.add, ("remote",)),
        (run.delete, ("local",)),
        (run.delete, ("remote",)),
        (run.edit_local_only, ()),
        (run.sync, ()),
        (run.sync, ()),
        (run.push, ()),
        (run.pull, ()),
    ]
    for _ in range(14):
        action, args = run.rng.choice(actions)
        action(*args)
    run.sync()
