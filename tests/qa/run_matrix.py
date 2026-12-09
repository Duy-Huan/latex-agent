"""Run the whole test matrix, the three surfaces at once, and write one report.

    python tests/qa/run_matrix.py --out matrix-report            # what CI runs
    python tests/qa/run_matrix.py --out matrix-report --doc docs/TEST_MATRIX.md

Fails when a case fails, or when a command, route, MCP tool or page handler has no case.
Everything runs in a sandbox with fake accounts; real agents are covered by tests/evals/.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
SURFACES = {
    "cli": ("cli_cases.py", "CLI (`lgit`)"),
    "api": ("api_cases.py", "HTTP, WebSocket và MCP"),
    "ui": ("ui_cases.py", "Web IDE (Playwright)"),
}

# Said out loud, so that a green matrix is never read as covering these.
NOT_COVERED = [
    "Tài khoản thật: GitHub, Overleaf, NotebookLM, Google Scholar (ở đây là đồ giả, không mạng).",
    "Đăng nhập qua Firefox của host (`flatpak-spawn`) và hộp thoại `zenity`.",
    "Lệnh cần `sudo`: `lgit update`, cập nhật plugin thật (CI chỉ cài/gỡ RPM ở job `install`).",
    "Nối hai máy thật qua SSH, Tailscale, ZeroTier.",
    "Agent thật (`claude`, `codex`, `agy`): xem `tests/evals/`; `codex` và `agy` chưa có eval.",
    "Tổ hợp nhiều thao tác đồng thời, tải lớn, trình duyệt khác Chromium, màn hình hẹp.",
]


def missing(name: str, data: dict[str, Any]) -> list[str]:
    if name == "cli":
        ran = {r["item"] for r in data["results"]}
        return [f"lgit {c}" for c in data["inventory"] if c not in ran]
    if name == "api":
        routes = [r for r in data["routes"] if r not in data["routes_used"]]
        return routes + [t for t in data["tools"] if t not in data["tools_used"]]
    return list(data["missing"])


def inventory(name: str, data: dict[str, Any]) -> str:
    if name == "cli":
        return f"{len(data['inventory'])} lệnh"
    if name == "api":
        return f"{len(data['routes'])} route, {len(data['tools'])} MCP tool"
    return f"{len(data['inventory'])} handler `on*` và các listener gắn bằng JS"


def junit(runs: dict[str, dict[str, Any]], path: Path) -> None:
    root = ET.Element("testsuites")
    for name, run in runs.items():
        results = run["results"]
        gaps = run["missing"]
        suite = ET.SubElement(
            root,
            "testsuite",
            name=f"matrix-{name}",
            tests=str(len(results) + len(gaps)),
            failures=str(sum(not r["passed"] for r in results) + len(gaps)),
        )
        for r in results:
            case = ET.SubElement(suite, "testcase", classname=f"{name}.{r['item']}", name=r["case"])
            if not r["passed"]:
                ET.SubElement(case, "failure", message=r["detail"][:300]).text = r["detail"]
        for gap in gaps:
            case = ET.SubElement(suite, "testcase", classname=f"{name}.coverage", name=gap)
            ET.SubElement(case, "failure", message="no case runs this")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def document(runs: dict[str, dict[str, Any]]) -> str:
    out = [
        "# Ma trận kiểm thử",
        "",
        "File này do `tests/qa/run_matrix.py --doc docs/TEST_MATRIX.md` sinh ra; đừng sửa tay.",
        "CI chạy cùng lệnh đó và fail khi có case lỗi, hoặc khi một lệnh, route, MCP tool hay",
        "handler của trang chưa có case nào.",
        "",
        "| Bề mặt | Danh mục lấy từ mã | Case | Đạt | Lỗi | Chưa có case |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, run in runs.items():
        results = run["results"]
        passed = sum(r["passed"] for r in results)
        out.append(
            f"| {SURFACES[name][1]} | {run['inventory']} | {len(results)} | {passed} "
            f"| {len(results) - passed} | {len(run['missing'])} |"
        )
    out += ["", "## Không nằm trong ma trận (không được tính là đạt)", ""]
    out += [f"- {line}" for line in NOT_COVERED]
    out += [
        "",
        '"Phủ 100%" nghĩa là mọi mục trong danh mục đều đã chạy ít nhất một case, không phải mọi',
        "đầu vào có thể có. Cột Nhánh: `ok` là đường thành công, `refused` là đường bị từ chối.",
    ]
    for name, run in runs.items():
        out += ["", f"## {SURFACES[name][1]}", "", "| Mục | Case | Nhánh | Kết quả |"]
        out += ["| --- | --- | --- | --- |"]
        for r in sorted(run["results"], key=lambda r: r["item"]):
            case = r["case"].replace("|", "\\|").replace("\n", " ")[:110]
            result = "đạt" if r["passed"] else "**LỖI**"
            out.append(f"| {r['item']} | `{case}` | {r['path']} | {result} |")
        if run["missing"]:
            out += ["", "Chưa có case:", ""] + [f"- `{gap}`" for gap in run["missing"]]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("matrix-report"))
    parser.add_argument("--doc", type=Path, help="also write the matrix as a Markdown document")
    parser.add_argument("--only", choices=SURFACES, action="append", help="run some surfaces")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = args.only or list(SURFACES)

    started = time.monotonic()
    running = {}
    for name in names:
        (out / f"{name}.json").unlink(missing_ok=True)
        log = (out / f"{name}.log").open("w", encoding="utf-8")
        argv = [sys.executable, str(HERE / SURFACES[name][0]), str(out / f"{name}.json")]
        running[name] = (subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT), log)

    runs: dict[str, dict[str, Any]] = {}
    failed = False
    for name, (process, log) in running.items():
        code = process.wait(timeout=2400)
        log.close()
        text = (out / f"{name}.log").read_text(encoding="utf-8", errors="replace")
        result = out / f"{name}.json"
        print(f"--- {name} (exit {code})")
        if not result.is_file():
            print(text[-4000:])
            failed = True
            continue
        data = json.loads(result.read_text(encoding="utf-8"))
        runs[name] = {
            "results": data["results"],
            "missing": missing(name, data),
            "inventory": inventory(name, data),
        }
        bad = [r for r in data["results"] if not r["passed"]]
        print(f"{len(data['results'])} cases, {len(bad)} failed, {len(runs[name]['missing'])} gaps")
        for r in bad:
            print(f"  FAIL [{r['item']}] {r['case']}: {r['detail'][:600]}")
        for gap in runs[name]["missing"]:
            print(f"  NO CASE {gap}")
        failed = failed or code != 0 or bool(bad) or bool(runs[name]["missing"])

    junit(runs, out / "junit.xml")
    if args.doc and len(runs) == len(SURFACES):
        args.doc.write_text(document(runs), encoding="utf-8")
    print(f"matrix {'FAILED' if failed else 'passed'} in {time.monotonic() - started:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
