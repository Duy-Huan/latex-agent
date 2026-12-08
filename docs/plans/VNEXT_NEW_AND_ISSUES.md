# Plan vNext: `lgit new` và Revision Ticket

Trạng thái: **đã viết xong cả 5 phần**, phát hành ở 1.11.0 sau 1.10.0. Làm song song theo yêu cầu của tác giả ngày 2026-12-09.

## Đã chốt với tác giả (2026-12-09)

- Thư mục theo chuẩn hiện tại: `.paper_materials/` (thay cho `materials/`), `images/exp/` (thay cho `image/exp/`), `others/raw_outputs/`, `sections/`.
- Chặn khỏi Overleaf bằng danh sách cứng trong `overleaf_wrapper.py` (`.agents` đã thêm ở 1.10.0). Không dùng `.olignore`.
- Quy trình giữ nguyên: mỗi phần là một merge riêng vào `dev`, test đạt 100% coverage; `dev` → `main` qua PR do agent nhánh main review.

## Điều chỉnh so với bản đề xuất, theo code hiện tại

- API dùng `/api/...`, không có `v1`.
- Đăng ký dự án bằng đường của `lgit register` (chưa có `lgit open`).
- `--from-overleaf <ID>` chỉ nhận project đã có trong tài khoản (mở template từ Gallery trước). LeafGit không tạo project Overleaf; liên kết vẫn do tác giả chạy trong terminal.
- `latexdiff` phải thêm vào phụ thuộc trong `nfpm.yaml`.
- `issue approve`/`reject` bắt buộc chạy trong terminal, không có MCP tool. Agent có terminal vẫn sửa được file ticket, nên đây là rào quy trình, không phải rào bảo mật.

## `lgit new`

`lgit new <name> (--from-overleaf <ID> | --template <tên>) [--with-memory|--no-memory]`, mặc định bật memory; Web UI có nút `+ New Project`.

1. Tạo thư mục, `git init`, commit đầu trên `main`, chuyển sang `dev`.
2. Template: `~/.config/leafgit/templates/<tên>/` trước, không có thì bản built-in (file dữ liệu, không viết cứng trong code); hoặc kéo từ Overleaf.
3. Cấu trúc: `.paper_materials/` (input chỉ đọc của paper-orchestra), `others/raw_outputs/`, `images/exp/` (chỉ ảnh thành phẩm), `sections/`.
4. Với memory: `AGENTS.md`; `.agents/skills/proj-domain/SKILL.md`; `.agents/skills/proj-memory-evolve/SKILL.md` (chỉ đề xuất, agent không tự sửa `SKILL.md`); `.agents/memory/{HANDOFF,DECISIONS,PITFALLS,PROPOSALS}.md`; `.agents/issues/`.
5. Đăng ký và mở dự án. Lỗi giữa chừng thì dọn sạch thư mục vừa tạo; không ghi đè thư mục đã có.

## Revision Ticket: `.agents/issues/REV-xxx.md`

```yaml
---
id: REV-001
source: "Reviewer #2 - Comment 4"
type: minor-wording          # minor-wording | major-method | new-exp | figure
status: open                 # open | blocked | in_progress | needs_review | resolved
target: "sections/03_method.tex#L45-L62"
conflicts_with: ["REV-005"]
depends_on: []
commit: ""
---

## Yêu cầu gốc
<Nguyên văn nhận xét của Reviewer hoặc ghi chú của tác giả>

## Hướng dẫn sửa (User chốt)
<Phương án giải quyết, bắt buộc khi có conflict>

## Phản hồi Reviewer (Agent nháp sau khi sửa)
> We thank the reviewer for this insightful comment...
```

- `open`/`blocked` → `in_progress` → `needs_review` → `resolved`.
- Agent chỉ nộp tới `needs_review`, kèm `commit` hợp lệ và bản nháp phản hồi. Chỉ người dùng `approve` hoặc `reject --note` (về `open`).
- `conflicts_with` chưa chốt trong *Hướng dẫn sửa* thì cảnh báo và không cho agent sửa `.tex`.
- CLI: `lgit issue list [--status] [--source]`, `new --source --type --target`, `show`, `approve`, `reject --note`, `export-rebuttal [--with-latexdiff <commit>]` (ra `response_to_reviewers.tex`).
- MCP: `leafgit_issue_list`, `leafgit_issue_get`, `leafgit_issue_create`, `leafgit_issue_submit_fix`.
- Web: panel Issues (lọc `status`/`source`, cảnh báo đỏ khi conflict, tạo ticket từ đoạn bôi đen, diff theo từng từ của `commit` cạnh PDF, `Approve` / `Request Changes`).

## Thứ tự

1. Template loader và dựng khung. Test: có/không memory, override của người dùng, không ghi đè.
2. CLI `lgit new`, `--from-overleaf`, đăng ký. Test: giả `overleaf-cli`, lỗi mạng/cookie thì rollback.
3. Modal `+ New Project` và REST API (cả local và remote). Test: API, project mới biên dịch sạch.
4. Issue store, state machine, CLI, `export-rebuttal`.
5. MCP tools, REST API, panel Issues.
