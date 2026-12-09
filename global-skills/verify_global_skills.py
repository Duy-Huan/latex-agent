#!/usr/bin/env python3
"""Verify global skill source files, installed copies, symlinks, and optional live CLIs."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is missing: sudo dnf install python3-pyyaml (or pip install pyyaml).")

SKILLS: tuple[str, ...] = (
    "paper-workflow-orchestrator",
    "academic-prose-guard",
    "fact-and-citation-lock",
    "latex-figure-craft",
    "critical-peer-reviewer",
    "git-overleaf-release-guard",
    "ask",
    "fix",
)

NAME_RE = re.compile(r"^[a-z0-9-]{1,64}\Z")
MAX_DESCRIPTION_LEN = 1024
CLAUDE_TIMEOUT_S = 90.0
AGY_PRINT_TIMEOUT = "120s"
AGY_SUBPROCESS_TIMEOUT_S = 135.0
AGY_PROMPT = "Print only the names of your available skills, one per line. Do not run any tools."


@dataclass(frozen=True)
class CheckResult:
    status: str  # "PASS", "FAIL", or "SKIP"
    name: str
    detail: str


def _compact_message(text: str, limit: int = 240) -> str:
    collapsed = " ".join(text.strip().split())
    if not collapsed:
        return "(no output)"
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3] + "..."


def resolve_home() -> Path:
    home_env = os.environ.get("HOME")
    return Path(home_env).expanduser() if home_env else Path.home()


def resolve_global_dir(home: Path) -> Path:
    env_dir = os.environ.get("LEAFGIT_GLOBAL_SKILLS_DIR")
    return Path(env_dir).expanduser() if env_dir else home / ".agents" / "global-skills"


def agent_skill_dirs(home: Path) -> list[tuple[str, Path]]:
    claude_env = os.environ.get("CLAUDE_CONFIG_DIR")
    claude_primary = (Path(claude_env).expanduser() if claude_env else home / ".claude") / "skills"
    claude_default = home / ".claude" / "skills"

    hermes_env = os.environ.get("HERMES_HOME")
    hermes_dir = (Path(hermes_env).expanduser() if hermes_env else home / ".hermes") / "skills"

    dirs: list[tuple[str, Path]] = [("claude", claude_primary)]
    if claude_default.resolve() != claude_primary.resolve():
        dirs.append(("claude-default", claude_default))
    dirs.extend(
        [
            ("agy", home / ".gemini" / "config" / "skills"),
            ("agents", home / ".agents" / "skills"),
            ("hermes", hermes_dir),
        ]
    )
    return dirs


def check_source_skill(source_dir: Path, skill: str) -> CheckResult:
    check_name = f"source:{skill}"
    skill_file = source_dir / skill / "SKILL.md"
    if not skill_file.is_file():
        return CheckResult("FAIL", check_name, f"missing {skill_file}")

    try:
        text = skill_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return CheckResult("FAIL", check_name, f"cannot read {skill_file}: {exc}")

    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return CheckResult("FAIL", check_name, "missing opening '---' frontmatter line")

    closing_idx = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if closing_idx is None:
        return CheckResult("FAIL", check_name, "missing closing '---' frontmatter line")

    frontmatter_raw = "\n".join(lines[1:closing_idx])
    body = "\n".join(lines[closing_idx + 1 :])

    try:
        data = yaml.safe_load(frontmatter_raw)
    except yaml.YAMLError as exc:
        return CheckResult("FAIL", check_name, f"invalid YAML frontmatter: {exc}")

    if not isinstance(data, dict):
        return CheckResult("FAIL", check_name, "frontmatter must be a YAML mapping")

    keys = set(data.keys())
    if keys != {"name", "description"}:
        got = sorted(str(k) for k in keys)
        return CheckResult(
            "FAIL",
            check_name,
            f"frontmatter keys must be exactly ['description', 'name'], got {got}",
        )

    name = data["name"]
    if not isinstance(name, str) or not NAME_RE.match(name):
        return CheckResult("FAIL", check_name, f"invalid name {name!r}")
    if name != skill:
        return CheckResult(
            "FAIL",
            check_name,
            f"frontmatter name {name!r} does not match folder {skill!r}",
        )

    description = data["description"]
    if not isinstance(description, str) or not description.strip():
        return CheckResult("FAIL", check_name, "description must be a non-empty string")
    if len(description) > MAX_DESCRIPTION_LEN:
        return CheckResult(
            "FAIL",
            check_name,
            f"description length {len(description)} exceeds {MAX_DESCRIPTION_LEN}",
        )

    if not body.strip():
        return CheckResult("FAIL", check_name, "body after frontmatter is empty")

    return CheckResult("PASS", check_name, "valid frontmatter and body")


def check_installed_skill(source_dir: Path, global_dir: Path, skill: str) -> CheckResult:
    check_name = f"installed:{skill}"
    src_file = source_dir / skill / "SKILL.md"
    dst_dir = global_dir / skill
    dst_file = dst_dir / "SKILL.md"

    if not src_file.is_file():
        return CheckResult("FAIL", check_name, f"source missing: {src_file}")
    if dst_dir.is_symlink():
        return CheckResult("FAIL", check_name, f"expected real directory, got symlink: {dst_dir}")
    if dst_file.is_symlink():
        return CheckResult("FAIL", check_name, f"expected real file, got symlink: {dst_file}")
    if not dst_file.is_file():
        return CheckResult("FAIL", check_name, f"missing installed file: {dst_file}")

    try:
        if dst_file.read_bytes() != src_file.read_bytes():
            return CheckResult("FAIL", check_name, f"differs from source: {dst_file}")
    except OSError as exc:
        return CheckResult("FAIL", check_name, f"cannot compare {dst_file}: {exc}")

    return CheckResult("PASS", check_name, f"byte-identical to source ({dst_file})")


def check_symlink(agent: str, folder: Path, global_dir: Path, skill: str) -> CheckResult:
    check_name = f"symlink:{agent}:{skill}"
    link = folder / skill
    expected = (global_dir / skill).resolve()

    if not link.is_symlink():
        if link.exists():
            return CheckResult("FAIL", check_name, f"{link} exists and is not a symlink")
        return CheckResult("FAIL", check_name, f"missing symlink {link}")

    try:
        raw_target = os.readlink(link)
    except OSError as exc:
        return CheckResult("FAIL", check_name, f"cannot readlink {link}: {exc}")

    if not os.path.isabs(raw_target):
        return CheckResult("FAIL", check_name, f"{link} target {raw_target!r} is not absolute")

    resolved = link.resolve()
    if resolved != expected:
        return CheckResult(
            "FAIL",
            check_name,
            f"{link} resolves to {resolved}, expected {expected}",
        )

    linked_skill = link / "SKILL.md"
    if not linked_skill.is_file():
        return CheckResult("FAIL", check_name, f"missing readable SKILL.md via {link}")
    try:
        linked_skill.read_bytes()
    except OSError as exc:
        return CheckResult("FAIL", check_name, f"cannot read {linked_skill}: {exc}")

    return CheckResult("PASS", check_name, f"{link} -> {raw_target}")


def _terminate_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is None:
        proc.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        proc.wait(timeout=5)


def check_live_claude() -> CheckResult:
    check_name = "live:claude"
    claude_bin = shutil.which("claude")
    if claude_bin is None:
        return CheckResult("SKIP", check_name, "claude not found on PATH")

    cmd = [
        claude_bin,
        "-p",
        "ok",
        "--model",
        "haiku",
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    with tempfile.TemporaryDirectory(prefix="verify-claude-") as tmpdir:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=tmpdir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            return CheckResult("FAIL", check_name, f"failed to launch claude: {exc}")

        assert proc.stdout is not None
        assert proc.stderr is not None
        selector = selectors.DefaultSelector()
        fd = proc.stdout.fileno()
        selector.register(fd, selectors.EVENT_READ)
        deadline = time.monotonic() + CLAUDE_TIMEOUT_S
        buf = b""
        init_event: dict[str, object] | None = None
        timed_out = False

        try:
            while init_event is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                events = selector.select(timeout=remaining)
                if not events:
                    timed_out = True
                    break
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict) and obj.get("subtype") == "init":
                        init_event = obj
                        break

            if init_event is None and not timed_out and buf.strip():
                try:
                    obj = json.loads(buf.decode("utf-8", errors="replace").strip())
                except json.JSONDecodeError:
                    obj = None
                if isinstance(obj, dict) and obj.get("subtype") == "init":
                    init_event = obj
        finally:
            selector.close()
            _terminate_process(proc)
            stderr_bytes = proc.stderr.read()
            proc.stdout.close()
            proc.stderr.close()

    if timed_out:
        return CheckResult(
            "FAIL",
            check_name,
            f"timed out after {int(CLAUDE_TIMEOUT_S)}s waiting for init event",
        )

    if init_event is None:
        stderr_msg = _compact_message(stderr_bytes.decode("utf-8", errors="replace"))
        return CheckResult(
            "FAIL",
            check_name,
            f"no init event received (exit {proc.returncode}): {stderr_msg}",
        )

    skills = init_event.get("skills")
    if not isinstance(skills, list):
        return CheckResult("FAIL", check_name, f"init event missing skills list: {skills!r}")

    missing = [skill for skill in SKILLS if skill not in skills]
    if missing:
        return CheckResult("FAIL", check_name, f"missing skills in init event: {missing}")

    return CheckResult("PASS", check_name, f"all {len(SKILLS)} skills listed in init event")


def check_live_agy() -> CheckResult:
    check_name = "live:agy"
    agy_bin = shutil.which("agy")
    if agy_bin is None:
        return CheckResult("SKIP", check_name, "agy not found on PATH")

    cmd = [agy_bin, "--print-timeout", AGY_PRINT_TIMEOUT, "-p", AGY_PROMPT]
    with tempfile.TemporaryDirectory(prefix="verify-agy-") as tmpdir:
        try:
            proc = subprocess.run(
                cmd,
                cwd=tmpdir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=AGY_SUBPROCESS_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return CheckResult("FAIL", check_name, f"timed out after {AGY_PRINT_TIMEOUT}")
        except OSError as exc:
            return CheckResult("FAIL", check_name, f"failed to launch agy: {exc}")

    if proc.returncode != 0:
        msg = _compact_message(proc.stderr or proc.stdout)
        return CheckResult("FAIL", check_name, f"agy exited {proc.returncode}: {msg}")

    missing = [skill for skill in SKILLS if skill not in proc.stdout]
    if missing:
        msg = _compact_message(proc.stdout or proc.stderr)
        return CheckResult("FAIL", check_name, f"missing skills {missing}; output: {msg}")

    return CheckResult("PASS", check_name, f"all {len(SKILLS)} skills listed in output")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify LeafGit global skills.")
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory containing the 6 skill folders (default: script directory).",
    )
    parser.add_argument(
        "--source-only",
        action="store_true",
        help="Check only source SKILL.md frontmatter and body.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Also run live CLI checks for claude and agy.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    source_dir = args.source.expanduser().resolve()

    results: list[CheckResult] = [check_source_skill(source_dir, skill) for skill in SKILLS]

    if not args.source_only:
        home = resolve_home()
        global_dir = resolve_global_dir(home)
        results.extend(check_installed_skill(source_dir, global_dir, skill) for skill in SKILLS)
        for agent, folder in agent_skill_dirs(home):
            for skill in SKILLS:
                results.append(check_symlink(agent, folder, global_dir, skill))

    if args.live:
        results.append(check_live_claude())
        results.append(check_live_agy())

    for result in results:
        print(f"{result.status} {result.name}: {result.detail}")

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    skipped = [r.name for r in results if r.status == "SKIP"]

    if skipped:
        skipped_list = ", ".join(skipped)
        print(
            f"Summary: {passed} passed, {failed} failed, {len(skipped)} skipped "
            f"({skipped_list} not on PATH; skipped checks do not fail the run)"
        )
    else:
        print(f"Summary: {passed} passed, {failed} failed, 0 skipped")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
