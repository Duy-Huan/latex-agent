"""What each part of LeafGit does, in the authors' language: `lgit help`, `/api/help` and the
Web UI's Help window show the same text."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# name -> (what it does, when it is used). Names of skills match the folders and files they
# describe (tests/test_help.py).
AGENT_SKILLS: dict[str, tuple[str, str]] = {
    "paper-workflow-orchestrator": (
        "Điều phối việc viết: đọc ngữ cảnh dự án, đi theo 5 bước có kiểm soát và gọi các skill "
        "khác đúng lúc để các phần không lệch nhau.",
        "Trước khi viết mới hoặc sửa cấu trúc bài (vd. 'viết phần Method').",
    ),
    "academic-prose-guard": (
        "Giữ văn phong học thuật: bỏ câu sáo rỗng kiểu AI, từ phóng đại không có chứng cứ, "
        "kiểm tra viết tắt, abstract và typography.",
        "Khi viết hoặc trau chuốt câu chữ.",
    ),
    "fact-and-citation-lock": (
        "Khoá số liệu và trích dẫn: mọi con số phải khớp file dữ liệu, không bịa citation, "
        "không đánh số cứng, công thức đúng chuẩn.",
        "Khi bài có số liệu, bảng kết quả, trích dẫn hoặc công thức.",
    ),
    "latex-figure-craft": (
        "Làm hình và bảng chuẩn tạp chí: vị trí float, caption, booktabs, đánh dấu kết quả "
        "tốt nhất, hình vector, chữ đọc được.",
        "Khi tạo hoặc sửa figure, TikZ, biểu đồ, bảng.",
    ),
    "critical-peer-reviewer": (
        "Đóng vai phản biện khó tính của tạp chí Q1: xem log biên dịch và bố cục PDF, chặn mẹo "
        "chỉnh template, lặp đến khi hết lỗi nghiêm trọng.",
        "Trước khi coi bài là xong, trước khi nộp, hoặc khi bạn nhờ review.",
    ),
    "git-overleaf-release-guard": (
        "Kiểm tra an toàn trước khi đẩy: dọn file build, giới hạn dung lượng, quét lộ danh tính "
        "(double-blind), từ chối đẩy khi còn conflict hoặc chưa qua review.",
        "Trước khi push/sync GitHub hay Overleaf, và trước khi nộp.",
    ),
    "ask": (
        "Chỉ trả lời câu hỏi về bài, không sửa file nào.",
        "Khi bạn chỉ muốn hỏi.",
    ),
}

PAPER_SKILLS: dict[str, tuple[str, str]] = {
    "ieee_conference": (
        "Quy tắc viết cho mẫu IEEE (IEEEtran hai cột, abstract dưới 200 từ, hình TikZ tách riêng).",
        "Bài hội nghị hoặc tạp chí IEEE.",
    ),
    "acm_sigconf": (
        "Quy tắc cho mẫu ACM sigconf (CCS concepts, keywords, phần hạn chế và đạo đức).",
        "Bài nộp ACM.",
    ),
    "thesis_monograph": (
        "Cấu trúc luận văn: mỗi chương một file trong chapters/, ký hiệu thống nhất, hình ở "
        "images/.",
        "Luận văn, luận án.",
    ),
    "tikz_diagram": (
        "Vẽ sơ đồ TikZ thành file riêng trong images/, biên dịch ra PDF rồi chèn vào bài.",
        "Khi cần sơ đồ, kiến trúc, lưu đồ.",
    ),
    "scoped_inline_edit": (
        "Sửa đúng đoạn được bôi chọn; ngoài đoạn đó không thể bị thay đổi.",
        "Khi dùng nút AI sửa đoạn đang chọn.",
    ),
    "leafgit_revise": (
        "Đọc nhận xét của reviewer, tách từng ý, sửa đúng chỗ, không bịa số liệu, xuất thư "
        "phản hồi.",
        "Khi có review cần trả lời.",
    ),
    "leafgit_remote": (
        "Gắn phiên agent đang chạy ở terminal vào tab chat của LeafGit để theo dõi.",
        "Sau khi gõ /leafgit-remote.",
    ),
    "notebooklm_research": (
        "Hỏi NotebookLM gắn với bài để lấy thông tin có nguồn, kiểm citation trước khi viết; "
        "khi NotebookLM lỗi thì dùng file .bib và tài liệu cục bộ.",
        "Related Work, so sánh baseline, trả lời reviewer.",
    ),
    "orca_pool": (
        "Chia việc cho nhiều agent (Claude, agy, codex) trên các worktree mà không đè file "
        "của nhau.",
        "Khi chạy nhiều agent cùng lúc.",
    ),
}

COMMANDS: dict[str, tuple[str, str]] = {
    "/leafgit-ask": ("Chỉ trả lời, không sửa file (gõ /ask vẫn được).", "Trong chat."),
    "/leafgit-remote": (
        "Cho LeafGit theo dõi một phiên Claude/agy/codex bạn mở ở ngoài.",
        "Trong terminal của agent.",
    ),
    "/remote-control": (
        "Lệnh của Claude Code: điều khiển phiên đang chạy từ claude.ai.",
        "Chỉ với Claude.",
    ),
}


def _items(table: dict[str, tuple[str, str]]) -> list[dict[str, str]]:
    return [{"name": name, "does": does, "when": when} for name, (does, when) in table.items()]


def help_groups(repo: Path | None = None) -> list[dict[str, Any]]:
    """The Help window's groups; a paper's own skills are listed when a repo is given."""
    groups = [
        {"title": "Lệnh trong chat và terminal", "items": _items(COMMANDS)},
        {"title": "Skill cho agent (tự chạy khi viết bài)", "items": _items(AGENT_SKILLS)},
        {"title": "Skill của bài báo (thư mục skills/)", "items": _items(PAPER_SKILLS)},
    ]
    if repo is not None:
        from leafgit.skills_manager import SkillsManager

        own = [
            {"name": s["name"], "does": s["title"], "when": s["rel_path"]}
            for s in SkillsManager(repo).list_skills()
            if s["source"] == "repo" and s["name"] not in PAPER_SKILLS
        ]
        if own:
            groups.append({"title": "Skill riêng của bài đang mở", "items": own})
    return groups
