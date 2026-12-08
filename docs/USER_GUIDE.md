# LeafGit v1.4.2 — Tài Liệu Hướng Dẫn Sử Dụng Toàn Tập (Web UI & CLI)

Tài liệu này hướng dẫn chi tiết cách sử dụng **LeafGit** — nền tảng viết & phản biện bài báo khoa học LaTeX local-first tích hợp trọn bộ: **gói cài Fedora RPM + Podman Quadlet** (`leafgit` / `lgit`), **Google NotebookLM (`notebooklm-py`) Grounded Research Bridge** (gắn 1-1 mỗi paper với 1 NotebookLM riêng, đồng bộ tự động URL arXiv/DOI từ `refs.bib` & `.paper_materials/`, truy cứu kiến thức có trích dẫn + Local Q&A Cache), **Real-Time Minor-Segment Git Diff & Per-Hunk Revert**, **Unified Auth Manager (`🔐 Accounts`)**, **Overleaf AI-Mode (Pinpoint Selection Edit + PDF.js TextLayer + Reverse SyncTeX + Hard Scope Lock)**, **Two-Tier Skills (`🔒 Core MCP Skills` + `🧩 Repo Custom Skills`)**, **Deep `/leafgit-revise` Multi-Reviewer Revision & Experiment-Gap Engine**, **Dual-Mode MCP Server (55 công cụ)** qua Streamable HTTP / SSE / `stdio`, giao diện **Thin CLI Chatbot Shell** + bảng **⚡ Live Agent Processes**, kiểm tra cấu trúc chuẩn (`lgit repo init` / `lgit repo check`), và quy trình chuẩn **Google Research PaperOrchestra**.

---

## Bắt đầu nhanh

> Kiến trúc hệ thống đầy đủ: [`ARCHITECTURE.md`](ARCHITECTURE.md). Cây thư mục chuẩn: [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md). Cài đặt chi tiết: [mục 3](#cài-đặt-bằng-rpm-fedora).

### Một lần trên mỗi máy

```bash
sudo dnf install ./leafgit-*.noarch.rpm
leafgit up                    # Web UI: http://127.0.0.1:8080
```

Mở Web UI → **Accounts** → **Sign in with Firefox** cho GitHub, Overleaf và NotebookLM. Kết nối agent bằng cấu hình mà `leafgit mcp-config` in ra.

### Một lần cho mỗi bài

Tạo sẵn project Overleaf (và notebook nếu dùng) bằng tay, rồi:

```bash
cd ~/papers/ten-bai
lgit repo init --title "Tên bài"     # luận văn: thêm --type thesis
lgit register --name ten-bai         # khởi động lại container
lgit link overleaf -p ten-bai        # chọn từ danh sách, tự khóa
lgit link notebooklm -p ten-bai      # tùy chọn
lgit ps                              # kiểm tra: ok, đúng tên project, (locked)
```

### Hằng ngày

```bash
lgit ps                          # đang có những bài nào, bài nào đổi gì
lgit sync -p ten-bai             # trước khi viết: lấy thay đổi từ Overleaf
#   ... viết bằng Web UI, editor của bạn, hoặc nhờ agent ...
lgit repo check -p ten-bai       # soát cấu trúc
lgit compile -p ten-bai
lgit sync -p ten-bai             # sau khi viết: đưa lên GitHub và Overleaf
```

Khi giao việc cho `claude` / `agy`, hãy nói rõ tên project (`-p ten-bai`) và yêu cầu đọc `AGENT.md`.

### Đọc kết quả đồng bộ

| Thông báo | Ý nghĩa | Việc cần làm |
|---|---|---|
| `3-way synced: ...` | Xong | Không |
| `Merge conflict in: <file>` | Hai bên sửa cùng chỗ; file của bạn còn nguyên | `git merge --allow-unrelated-histories leafgit/overleaf-remote`, sửa, commit, `sync` lại |
| `edited on Overleaf during the sync ...` | Có người đang gõ liên tục | Chờ rồi `sync` lại |
| `CONFLICT, changed on Overleaf and not overwritten` | Hình bị Git bỏ qua đã đổi trên Overleaf | Lấy bản của họ: xóa file ở máy rồi `sync`. Giữ bản của bạn: `lgit push --force` |
| `git-ignored here but on Overleaf` | File bí mật hoặc nháp đã lỡ lên Overleaf | Xóa tay trên Overleaf |
| `not synced (do it on Overleaf)` | LeafGit không gửi được file đó | Thao tác tay rồi `sync` lại |
| `too large for Overleaf (2 MB)` | Tài liệu quá lớn | Tách file |

---

## 1. Cấu trúc chuẩn của một Paper Repository

Mỗi repo bài báo (hoặc luận văn) tách biệt hoàn toàn **nguyên liệu nghiên cứu, dữ liệu dự án & cấu hình AI** (chỉ lưu trên GitHub) với **mã nguồn LaTeX** (đồng bộ 2 chiều với Overleaf). Xem đặc tả đầy đủ (cả cây bài báo lẫn luận văn, bảng đồng bộ và toàn bộ luật `lgit repo check`) tại **[`docs/PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md)**.

```text
paper-repo/
├── .claude/                        # Chỉ GitHub — slash command /leafgit-remote & hooks
│   ├── commands/leafgit-remote.md  # Lệnh /leafgit-remote đồng bộ song song Claude Web & LeafGit
│   └── settings.local.json         # Hook chuẩn Claude Code (UserPromptSubmit, Stop, PreCompact)
├── .paper_materials/               # Chỉ GitHub — nguyên liệu cho PaperOrchestra & AI agents
│   ├── 01_idea_summary.md          # (I) Ý tưởng & đóng góp chính
│   ├── 02_experimental_logs/       # (E) Kết quả CSV, JSON metrics, log train PyTorch/MATLAB
│   ├── 03_latex_template/          # (T) Template gốc của hội nghị/tạp chí
│   ├── 04_conference_guideline.md  # (G) Giới hạn trang, Double-Blind, format IEEE/ACM
│   ├── agent_sessions/             # Lịch sử phiên zero-conflict (records/*.json) + active_remotes.json + hooks
│   ├── reviews/                    # Phản biện nhiều vòng (round_1_stanford.md, round_2_ieee.md) + Matrix 4 cột
│   ├── orchestra_state.json        # Trạng thái 5 bước PaperOrchestra & lịch sử AgentReview
│   └── bib_knowledge.json          # Cache metadata Semantic Scholar / Crossref / PDF trích xuất
├── others/                         # Chỉ GitHub — mọi dữ liệu, script, notebook, slide khác của dự án
│   ├── data/                       # Dữ liệu thô / bảng kết quả (tự tạo bởi `lgit repo init`)
│   └── <muc-dich>/                 # Tổ chức tự do theo mục đích (scripts/, slides/, notes/, ...)
├── skills/                         # Chỉ GitHub — luật viết báo & vẽ hình bắt buộc cho AI
│   ├── ieee_conference.md
│   ├── acm_sigconf.md
│   ├── thesis_monograph.md
│   ├── tikz_diagram.md
│   └── leafgit_remote.md
├── images/                         # Đồng bộ Overleaf — ảnh & file TikZ .tex độc lập + .pdf đã biên dịch
├── main.tex                        # Mã nguồn LaTeX chính đồng bộ Overleaf
├── sections/                       # Các mục nội dung bài báo (luận văn dùng frontmatter/ & chapters/)
├── refs.bib                        # Cơ sở dữ liệu trích dẫn chuẩn hóa
└── AGENT.md / AGENTS.md / CLAUDE.md# Chỉ GitHub — hướng dẫn vận hành cho AI agent (không đẩy Overleaf)
```

**Quy tắc đồng bộ cốt lõi:**
- Tệp bị Git bỏ qua (`.gitignore`) **không bao giờ** lên Overleaf — ngoại lệ duy nhất là **hình PDF được nhúng bằng `\includegraphics`**.
- `others/`, `.paper_materials/`, `skills/`, `.claude/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` **không bao giờ** lên Overleaf; tất cả chúng (trừ tệp bị `.gitignore`) đều lên **GitHub**.

---

## ⚙ Settings và cập nhật

Nút **⚙** trên thanh trên cùng gom mọi cấu hình:

| Mục | Nội dung |
|---|---|
| Accounts | Đăng nhập GitHub, Overleaf, NotebookLM (nút **Accounts** mở thẳng mục này) |
| Active paper | Chọn và khóa project Overleaf / notebook |
| Projects | Đăng ký hoặc **Open Project…** |
| Auto-sync | Chu kỳ và bật/tắt daemon |
| Agents | Tên máy, vai trò, cấu hình MCP để copy |
| Appearance | Sáng / tối |
| Updates | Version đang chạy, release mới nhất, **Check now**, **Update** |

**Cập nhật (chỉ bản cài RPM):** LeafGit kiểm tra GitHub mỗi ngày; có bản mới thì nút ⚙ hiện chấm vàng. Bấm **Update**: tải image mới (vài GB), host hỏi mật khẩu, cài RPM rồi khởi động lại. Terminal, biên dịch và MCP đang chạy bị ngắt. Bấm hủy mật khẩu thì không có gì thay đổi. Trong terminal dùng `leafgit update`.

Cài tay (lần đầu, hoặc từ bản trước 1.7.0): `sudo dnf install ./leafgit-<version>.noarch.rpm`, rồi `leafgit up` (từ 1.7.1, lệnh này tự khởi động lại container đang chạy bản cũ; ở 1.7.0 dùng `leafgit down && leafgit up`).

## 2. Hướng dẫn chi tiết Giao diện Web UI (7 Tab)

- **Bản cài RPM (khuyến nghị):** khởi động bằng `leafgit up`, sau đó mở trình duyệt tại **`http://127.0.0.1:8080`** (MCP chạy tại **`http://127.0.0.1:8090/mcp`**).
- **Môi trường phát triển (Python cục bộ hoặc `docker-compose.yml`):**
  ```bash
  lgit ui --host 0.0.0.0 --port 8765
  ```
  Sau đó mở trình duyệt tại `http://localhost:8765`.

---

### Tab 1: LaTeX IDE & Live PDF Viewer (`1. LaTeX IDE`)

Cho phép soạn thảo trực tiếp các file `.tex`, `.bib`, biên dịch tức thì bằng `pdflatex` / `xelatex` / `lualatex` ngay trên máy cục bộ (`Ctrl+S`), xem PDF trực tiếp bằng PDF.js, tìm kiếm/thay thế toàn dự án kiểu Overleaf và hiển thị chẩn đoán lỗi biên dịch theo từng dòng. Trên bản RPM, nút **Open Project…** cho phép chọn thư mục repo trên máy host để đăng ký và mount vào container.

#### 1.1. Trình soạn thảo CodeMirror & Live PDF
![Tab 1: LaTeX IDE và trình xem PDF trực tiếp](screenshots/leafgit_ide_pdf.png)

#### 1.2. Tìm kiếm, Grep toàn dự án & Thay thế (`Find / Grep / Replace`)
Nhấn biểu tượng kính lúp (`Find/Grep`) trên thanh công cụ để tìm chuỗi trong toàn bộ file `.tex` / `.bib` hoặc thay thế nhanh trong file đang mở.
![Tìm kiếm toàn dự án và thay thế kiểu Overleaf](screenshots/leafgit_find_grep.png)

#### 1.3. Chẩn đoán lỗi biên dịch trực quan (`Compile Diagnostics`)
Khi có macro chưa khai báo hoặc lỗi cú pháp LaTeX, hệ thống phân tích log `pdflatex` và báo chính xác dòng lỗi ngay dưới khung editor.
![Chẩn đoán lỗi biên dịch LaTeX trực quan](screenshots/leafgit_compile_error.png)

---

### Tab 2: Giám sát Git & Đồng bộ Overleaf (`2. Git & Sync`)

Hiển thị **Git Diff** trực quan, cây lịch sử commit (**GitTree**), trạng thái đồng bộ 3 chiều (**3-Way Sync** không ghi đè mất dữ liệu), đối chiếu **Worktree Parity** giữa Local Git và Overleaf, cùng luồng sự kiện WebSocket thời gian thực (`Event Log`). Bạn có thể gõ commit message và nhấn **Commit** ngay trên Web UI.

![Tab 2: Giám sát Git Diff, GitTree và WebSocket Event Log](screenshots/leafgit_git_sync.png)

---

### Tab 3: Kiểm thử MCP Server (`3. MCP`)

Liệt kê toàn bộ **55 công cụ MCP chính thức** mà LeafGit cung cấp cho AI Agent (`list_projects`, `check_repo_layout`, `init_repo_layout`, `git_status_and_diff`, `write_latex_file`, `compile_project`, `create_and_compile_tikz_figure`, `apply_reviewer_revision`, `orchestra_get_stage_prompt`, `read_cited_paper`, `notebooklm_query`, ...). Bạn có thể chọn bất kỳ tool nào, truyền tham số JSON và chạy thử trực tiếp ngay trên trình duyệt, đồng thời sao chép cấu hình kết nối cho `claude`, `agy` và `codex`.

![Tab 3: MCP Server Inspector và Playground](screenshots/leafgit_mcp_server.png)

---

### Tab 4: Quản lý Tài liệu tham khảo trực quan (`4. Refs`)

Quản lý toàn bộ file `refs.bib` dưới dạng thẻ trực quan:
- **Tìm & đồng bộ Google Scholar BibTeX:** tìm kiếm và chuẩn hóa chuỗi BibTeX gốc từ nút `Cite -> BibTeX` của Google Scholar.
- **Liên kết 1 chạm:** bấm trực tiếp vào link **Google Scholar**, **DOI**, hoặc **Open Access PDF**.
- **Enrich Semantic Scholar & Read Paper:** làm giàu metadata (abstract, TLDR, số trích dẫn) và trích xuất nội dung PDF bài báo gốc qua `pypdf` để AI đọc kỹ trước khi viết *Introduction* / *Related Work*.
- **Verify Citations:** đối chiếu mọi lệnh `\cite{...}` trong toàn bộ file `.tex` với `refs.bib` để phát hiện trích dẫn thiếu hoặc thừa.

![Tab 4: Trình quản lý tài liệu tham khảo BibTeX và Google Scholar](screenshots/leafgit_references_bib.png)

---

### Tab 5: Giao diện Chat AI chuẩn Claude Web & Gemini Web (`5. AI Sessions`)

Trải nghiệm hội thoại toàn màn hình thiết kế theo chuẩn **Claude Web & Gemini Web** dành riêng cho viết bài báo khoa học:
- **Thanh bên trái (Sidebar):** nút **+ New Chat Session**, danh sách hội thoại gần đây (phân biệt bằng chấm màu terracotta cho **Claude** và xanh cyan cho **Antigravity**), cụm **Remote Web Sessions** (`✦ Claude Web` & `◈ Antigravity`), và nút sao chép nhanh cấu hình MCP (`?agent=claude`, `?agent=agy`).
- **Khung hội thoại trung tâm (`max-w-3xl`):**
  - Chọn nhanh tác nhân (`Claude CLI` / `Antigravity`), nút **Open in Claude Web ↗** / **Open in Antigravity Web ↗**, xem **Git Diff** commit, và accordion thu gọn các công cụ MCP đã gọi.
  - **Khung soạn thảo đa phương tiện (Multimodal Composer):** hỗ trợ **dán ảnh chụp màn hình trực tiếp bằng `Ctrl+V`**, **kéo-thả file (Drag & Drop)** hoặc bấm **`+ Attach` / `🖼 Image`** (PNG, JPG, PDF, CSV, `.tex`, `.bib`, `.md`), chọn nhanh `Skill` bắt buộc (`ieee_conference`, `tikz_diagram`, ...). Mọi file đính kèm tự động lưu vào `.paper_materials/chat_attachments/` (cô lập khỏi Overleaf) và tự chuyển tiếp `@path` vào PTY CLI khi terminal đang kết nối.
  - **Kết nối Remote Web Session:** modal **Connect Remote Web Session** hỗ trợ kích hoạt `/remote-control` sang **Claude Web** (`https://claude.ai/code/...`) hoặc **Antigravity Web** (`https://antigravity.google/...`), tự động bắt URL từ PTY và gắn nút mở nhanh lên đầu phiên chat.
- **Ngăn kéo CLI Terminal (`xterm.js` PTY bên phải):** có thể ẩn/hiện bằng nút `⌘ CLI Terminal`, chạy trực tiếp `claude`, `agy`, `shell`, gửi nhanh `/remote`, **Detach** (giữ phiên sống trên nền cho `/remote-control`), và **Kill**.

![Tab 5: Giao diện Chat chuẩn Claude Web và Gemini Web kèm đính kèm ảnh và PTY](screenshots/leafgit_ai_sessions_pty.png)

#### 5.1. Live Model Pool thời gian thực (Claude · Antigravity · OpenAI Codex)
Bấm vào nút tên model trên thanh tiêu đề để mở **Live Model Pool** và bấm **↻ Sync Live** để truy vấn danh sách model mới nhất trực tiếp theo thời gian thực từ nhà cung cấp:
- **✦ Claude:** truy vấn trực tiếp **Anthropic Models API** (`GET /v1/models` qua `ANTHROPIC_API_KEY`).
- **◈ Antigravity:** truy vấn theo thứ tự **Antigravity Models API** (`ANTIGRAVITY_MODELS_URL`) -> CLI cục bộ **`agy models --json`** -> file cấu hình `~/.config/agy/models.json`.
- **⬡ OpenAI Codex:** truy vấn trực tiếp **OpenAI Models API** (`GET /v1/models` qua `OPENAI_API_KEY`).
- Tự động cache 5 phút và hiển thị rõ trạng thái nguồn live (`anthropic_api`, `agy_cli`, `openai_api`, hoặc `offline_default`) ngay chân popover.

![Live Model Pool thời gian thực cho Claude, Antigravity và OpenAI Codex](screenshots/leafgit_model_pool.png)

#### 5.2. Kiến trúc 1-Session dài hạn chuẩn Claude (Living Context Summary, `/compact` & Pinned Files)
Mở tab **Context** ở ngăn kéo bên phải (hoặc bấm `Ctrl+K` -> *Compact Active AI Session Context*) để làm việc trên **1 phiên duy nhất xuyên suốt quá trình viết bài báo**:
- **Context Window Meter:** hiển thị dung lượng ngữ cảnh đang dùng (`k / 200k`) và số lần nén.
- **⚡ Compact Context:** nén lịch sử cũ thành thẻ thu gọn **`⚡ Context Compacted · Summary preserved`** ngay trong dòng hội thoại, giúp tiết kiệm token mà vẫn giữ nguyên các quyết định quan trọng.
- **Pinned Context Files (`@file`):** ghim cố định `main.tex`, `skills/ieee_conference.md`, `.paper_materials/01_idea_summary.md` vào ngữ cảnh sống (đồng bộ qua 3 MCP tools: `get_session_context`, `compact_session_context`, `update_session_pins`).

![Giao diện Claude Session Context Summary, Pinned Files và Compaction Divider](screenshots/leafgit_claude_session_context.png)

---

### Tab 6: Quy trình PaperOrchestra, Skills & Ma trận Phản biện (`6. Orchestra`)

Bảng điều phối toàn bộ vòng đời viết báo chuẩn học thuật:
- **Thanh tiến trình 5 bước PaperOrchestra:** `0. Materials` -> `1. Outline Agent` -> `2-3. Plot & Lit` -> `4. Writing Agent` -> `5. AgentReview` (tự động tạo Git checkpoint và **Auto-Rollback** nếu điểm đánh giá bị `degradation`, giữ nguyên `.paper_materials/`, `.leafgit/` và `others/`).
- **Kho `.paper_materials/` (Cô lập khỏi Overleaf):** tải lên file CSV/JSON log thí nghiệm, template, guideline hoặc sửa trực tiếp Markdown ngay trên Web UI.
- **Trình sửa JSON Outline & AgentReview:** duyệt cấu trúc dàn ý bài báo và theo dõi lịch sử chấm điểm qua từng vòng review nội bộ.
- **Kỹ năng viết báo & vẽ hình TikZ (`skills/`):** quản lý và chỉnh sửa trực tiếp các file luật bắt buộc (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`) mà AI phải đọc trước khi viết bài hoặc vẽ hình vào thư mục `images/`.
- **Phản biện & Ma trận giải trình 4 cột (`.paper_materials/reviews/`):** hiển thị rõ ràng từng vòng review (`round_1_stanford.md`, `round_2_ieee_tgrs.md`) theo bảng 4 cột: **Ý kiến Reviewer | Mức độ (Major/Minor) | File/Dòng sửa | Nội dung giải trình**.

![Tab 6: PaperOrchestra, kho nguyên liệu, Skills và Ma trận Phản biện 4 cột](screenshots/leafgit_paper_orchestra.png)

---

### Tab 7: Google NotebookLM 3-Pane Studio (`NotebookLM`)

Giao diện mô phỏng trực tiếp **Google NotebookLM Web UI (3 cột Sources | Chat | Studio)** gắn 1-1 với từng repo bài báo và đồng bộ thời gian thực qua WebSocket (`/ws/events`) khi Claude / Agy / Codex gọi MCP tool `notebooklm_query`:
- **Cột trái (`Sources`):** gắn kết 1-1 NotebookLM theo ID có sẵn trong tài khoản, gắn xong tự khóa (`notebooklm_config.json`), bấm **`+ Add source`** (URL arXiv/DOI/PDF hoặc `.paper_materials/`), **`↻ Sync refs.bib`** tự trích xuất link từ `*.bib` và chống trùng lặp, tick chọn nguồn đồng bộ.
- **Cột giữa (`Chat`):** thẻ tổng quan Notebook kèm 3 nút gợi ý câu hỏi nghiên cứu nhanh (`Compare baselines & metrics`, `Identify research gaps`, `Extract equations & notation`), luồng hỏi-đáp có trích dẫn nguồn, nhãn `cached` / `live`, nút **`📌 Save to Studio Note`** / **`📋 Copy`**, và thanh nhập nổi dạng pill (`Start typing...` + bộ đếm nguồn + nút gửi tròn `↑`).
- **Cột phải (`Studio`):** 4 ô tác vụ tổng hợp (`Briefing Doc`, `Baseline Matrix`, `Reviewer FAQ`, `Study Outline`) + khu **Studio Notes** lưu bền vững tại `.paper_materials/notebooklm_studio_notes.json` (tạo mới `+ Add note`, lưu từ câu trả lời Chat, xóa nhanh).

![Tab 7: Giao diện Google NotebookLM 3-Pane Studio (Sources, Chat, Studio) đồng bộ thời gian thực](screenshots/leafgit_notebooklm_studio.png)

---

## 3. Sổ tay đầy đủ các dòng lệnh CLI (`leafgit` & `lgit`)

Toàn bộ chức năng trên Web UI đều có lệnh CLI tương ứng thông qua `lgit` (và lệnh điều khiển container `leafgit` khi cài bằng RPM).

### Cài đặt bằng RPM (Fedora)

Tải tệp `.noarch.rpm` từ trang **GitHub Releases** và cài đặt trên máy host Fedora (yêu cầu `podman` và `python3`):

```bash
sudo dnf install ./leafgit-*.noarch.rpm
```

Nếu chạy AI CLI bên trong Toolbx `ai-agents`, chạy một lần duy nhất trong container `ai-agents` để liên kết hai lệnh sang máy host:

```bash
sudo ln -s /run/host/usr/bin/leafgit /usr/local/bin/leafgit
sudo ln -s /run/host/usr/bin/lgit /usr/local/bin/lgit
```

- **Điều khiển container (`leafgit`):** `leafgit up`, `leafgit down`, `leafgit status`, `leafgit logs [-f]`, `leafgit update` (cài release mới nhất, hỏi mật khẩu), `leafgit mcp-config`. Web UI chạy tại `http://127.0.0.1:8080`, MCP tại `http://127.0.0.1:8090/mcp`.
- **Phân biệt lệnh & đăng ký repo:** `leafgit status` kiểm tra trạng thái **container**, còn `lgit status` kiểm tra trạng thái **bài báo** (`lgit ps [--json]` liệt kê mọi dự án đã đăng ký kèm trạng thái). Chạy `lgit register` / `lgit unregister` ngay trong thư mục repo; chỉ những repo đã đăng ký mới được mount vào container, và việc đăng ký/hủy đăng ký sẽ khởi động lại container.
- **Giới hạn thư mục repo:** phải là một Git repo (hoặc Git worktree thật) nằm dưới `$HOME` hoặc `/mnt`, không có khoảng trắng/ký tự đặc biệt, không nằm trong thư mục ẩn (bắt đầu bằng `.`), và nằm trên hệ thống tệp `btrfs`/`ext2`/`ext3`/`ext4`/`xfs` khi bật SELinux (không hỗ trợ `rclone`, `NTFS`, `exFAT`).
- **Đăng nhập (hộp thoại `🔐 Accounts` trên Web UI):**
  - **GitHub:** **chỉ** đăng nhập qua `gh auth login` — bấm **Sign in with Firefox** trong Accounts (mở `https://github.com/login/device` và hiển thị mã dùng một lần) hoặc chạy `lgit auth github` (`lgit auth github --logout` để đăng xuất). Không dùng Personal Access Token (PAT).
  - **Overleaf & NotebookLM:** bấm **Sign in with Firefox** trong Accounts; LeafGit mở Firefox với một profile riêng (`~/.local/share/leafgit/firefox`) và tự kiểm tra/nhập cookie. Với Overleaf, bạn vẫn có thể dán cookie `overleaf_session2` thủ công trên Web UI hoặc qua `lgit auth overleaf --cookie "..."`.
- **Gỡ cài đặt:** chạy `leafgit uninstall` (dừng LeafGit, gỡ mount, unit, image, skill; giữ cấu hình và phiên đăng nhập, thêm `--purge` để xóa cả), sau đó `sudo dnf remove leafgit`; trong Toolbx xóa thêm hai symlink `/usr/local/bin/{leafgit,lgit}`. Repo bài báo không bao giờ bị đụng đến. Nhãn SELinux của repo đã đăng ký không tự trả lại (`restorecon -R <repo>` nếu cần).

### 3.1. Đăng nhập, Đăng ký & Quản lý Dự án

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit register [PATH] [--name N] [--overleaf-id ID]` | *(Bản RPM)* Mount một Git repo trên host vào container (tự khởi động lại container) và đăng ký vào LeafGit. |
| `lgit unregister [PATH]` | *(Bản RPM)* Ngừng mount repo khỏi container (không xóa tệp trên ổ cứng). |
| `lgit ps [--json]` | Liệt kê tất cả dự án đã đăng ký như `podman ps`: tên (`*` là dự án đang chọn), trạng thái (`ok`\|`missing`\|`no git`), nhánh Git, số tệp thay đổi, trạng thái liên kết Overleaf, đường dẫn. Dùng `--json` cho script/AI agent. |
| `lgit auth status` | Xem trạng thái đăng nhập GitHub (`gh`) và Overleaf (đã ẩn giá trị nhạy cảm). |
| `lgit auth github [--logout]` | Đăng nhập GitHub bằng `gh auth login` (device flow) để Git dùng chung, hoặc đăng xuất với `--logout`. |
| `lgit auth overleaf --cookie "<cookie>"` | Lưu cookie `overleaf_session2` và cập nhật trạng thái kết nối Overleaf. |
| `lgit login --cookie "<overleaf_session2>"` | Xác thực trực tiếp `overleaf-cli` bằng cookie phiên Overleaf Free. |
| `lgit project add <tên> <đường_dẫn> --overleaf-id <id> [--main-tex main.tex] [--engine pdflatex]` | Đăng ký dự án trực tiếp vào registry (dùng trong container hoặc bản cài Python). |
| `lgit project list` | Liệt kê toàn bộ dự án LaTeX đã đăng ký và dự án đang kích hoạt. |
| `lgit project use <tên>` | Chuyển đổi sang dự án đang làm việc. |
| `lgit project remove <tên>` | Gỡ dự án khỏi registry của LeafGit (không xóa file trên ổ cứng). |
| `lgit status` | Xem dự án đang mở, trạng thái Git working tree và sức khỏe phiên Overleaf. |

#### Chọn và khóa project Overleaf / notebook NotebookLM

Đăng nhập xong, bạn tự chọn project và notebook **đã có sẵn** cho từng bài. LeafGit không bao giờ tạo mới, và chỉ nhận ID có trong tài khoản của bạn.

| Lệnh | Việc làm |
|---|---|
| `lgit overleaf list [--json]` | Liệt kê project Overleaf, kèm bài nào đang dùng |
| `lgit nlm list [--json]` | Liệt kê notebook NotebookLM, kèm bài nào đang dùng |
| `lgit link overleaf [ID] [-p <tên>]` | Chọn từ danh sách (hoặc đưa ID), liên kết và **khóa** |
| `lgit link notebooklm [ID] [-p <tên>]` | Như trên, cho notebook |
| `lgit unlock overleaf\|notebooklm [-p <tên>]` | Mở khóa (phải gõ lại tên bài) để đổi sang cái khác |
| `lgit ps` | Xem mỗi bài đang gắn với project/notebook nào, đã khóa chưa |

Trên Web UI: mở **⚙ Settings → Active paper**, mục **Links of the active paper**, chọn rồi bấm **Link & lock**.

- `link` và `unlock` cần terminal thật, nên shell không tương tác của agent không chạy được. Agent cũng không còn tool MCP `notebooklm_bind`.
- Khóa là rào chắn chống làm nhầm, **không** phải phân quyền: một tiến trình có quyền ghi file của bạn vẫn sửa được cấu hình. LeafGit cũng không chặn được agent tạo project bằng công cụ khác nằm ngoài nó.
- Liên kết notebook lưu trong repo (`.paper_materials/notebooklm_config.json`) nên theo Git sang máy khác. Liên kết Overleaf lưu theo từng máy.
- Đổi sang project Overleaf khác thì lịch sử đồng bộ cũ bị bỏ: lần `sync` đầu sẽ báo xung đột ở file hai bên khác nhau.

### 3.2. Biên dịch, Đồng bộ 3-Way Git <-> Overleaf & Giám sát

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex\|latexmk]` | Biên dịch dự án LaTeX cục bộ bằng TeX Live. |
| `lgit pull [-p <project>] [--no-backup]` | Tự động backup Git cục bộ rồi kéo bản mới nhất từ Overleaf (giữ nguyên `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` và tệp bị `.gitignore`). |
| `lgit push [-p <project>] [-m "<msg>"] [--no-github] [--force]` | Commit thay đổi cục bộ, đẩy lên GitHub và đẩy file LaTeX (kèm hình PDF được `\includegraphics`) lên Overleaf; bỏ qua tệp bị `.gitignore`, `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`. File đã bị sửa/xóa trên Overleaf được giữ nguyên và báo lại (nên chạy `lgit sync`; `--force` để ghi đè). File văn bản > 2 MB bị bỏ qua và báo tên. |
| `lgit sync [-p <project>] [-d 3way\|pull\|push\|both] [-m "<msg>"] [--dry-run] [--no-github]` | Đồng bộ 2 chiều an toàn bằng thuật toán **3-way Git merge** giữa GitHub và Overleaf. |
| `lgit daemon [-i <giây>] [--once] [--no-github]` | Chạy nền Auto-Sync Daemon (mặc định 300 giây/lần). |
| `lgit monitor [-p <project>] [-n <số_sự_kiện>]` | Hiển thị dashboard trạng thái đồng bộ, đối chiếu Worktree Parity và đồ thị GitTree ngay trên terminal. |

#### Những gì không được gửi lên Overleaf

- **File bị Git bỏ qua** (`.gitignore`, `.git/info/exclude`) và chưa được track thì không bao giờ được `push`/`sync` lên Overleaf. File đã track (kể cả thêm bằng `git add -f`) vẫn được gửi.
- **Ngoại lệ:** hình PDF được `\includegraphics` vẫn được gửi dù bị ignore, vì Overleaf cần nó để biên dịch. File `.tex`/dữ liệu bị ignore mà bài báo cần thì hãy track nó (`git add -f`).
- **File đã lỡ lên Overleaf:** LeafGit không tự xóa, chỉ nêu tên (`git-ignored here but on Overleaf`). Hãy xóa tay trên Overleaf và đổi mật khẩu/token nếu file chứa bí mật.
- **Hình PDF bị ignore mà người khác thay trên Overleaf:** Git không merge được, nên mỗi lần `sync` đều báo `CONFLICT` và không bên nào bị ghi đè. Lấy bản của họ: xóa file ở máy rồi `lgit sync`. Giữ bản của bạn: `lgit push --force` (ghi đè mọi file đang bị chặn).
- **Bạn đang sửa trên Overleaf trong lúc `sync`/`push`:** LeafGit chỉ gửi những từ đã đổi (comment ở phần khác được giữ), và chỉ ghi khi tài liệu vẫn đúng như bản vừa tải về. Nếu đã khác, `sync` tải lại, merge rồi gửi tiếp (tối đa thêm 2 lần); sửa trùng chỗ thì báo xung đột. Ảnh và thao tác xóa được kiểm tra bằng một lần tải ngay trước khi ghi, nên vẫn còn khe hở vài giây.

### 3.3. Khởi chạy Web UI & MCP Server

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit ui [--host 0.0.0.0] [--port 8765]` | Khởi động Web IDE (7 tab) đồng thời mở cổng MCP Streamable HTTP (`/mcp`, `/mcp/http`) và SSE (`/mcp/sse`). |
| `lgit mcp` | Khởi động LeafGit FastMCP server ở chế độ `stdio`. |

### 3.4. Quản lý BibTeX, Google Scholar & Đọc Paper gốc (`lgit bib`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit bib list [-b refs.bib] [-p <project>]` | Liệt kê các mục trong `.bib` kèm liên kết Google Scholar. |
| `lgit bib search "<tên bài báo>" [--add] [-b refs.bib]` | Truy vấn và lấy chuỗi BibTeX chuẩn từ Google Scholar (`Cite -> BibTeX`). |
| `lgit bib normalize [-b refs.bib] [--no-scholar] [-k <key>]` | Đồng bộ và chuẩn hóa file `.bib` theo nguồn Google Scholar. |
| `lgit bib enrich [-b refs.bib] [-k <key>]` | Làm giàu metadata (abstract, TLDR, citation count, open-access PDF) qua Semantic Scholar API chính thức. |
| `lgit bib read <citation_key> [-b refs.bib]` | Đọc tóm tắt xác thực, TLDR và nội dung trích xuất từ PDF gốc của bài báo được trích dẫn. |
| `lgit bib verify [-b refs.bib]` | Kiểm tra toàn bộ `\cite{...}` trong các file `.tex` đối chiếu với `.bib` để tránh trích dẫn ảo/thiếu. |

### 3.5. Kho nguyên liệu `.paper_materials/` & Quy trình PaperOrchestra

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit materials import <file> --kind <idea\|experiment\|template\|guideline> [-p <project>]` | Nhập ý tưởng, log thí nghiệm (CSV/JSON), template LaTeX hoặc guideline hội nghị vào `.paper_materials/`. |
| `lgit materials list [-k <kind>] [-p <project>]` | Liệt kê nguyên liệu nghiên cứu đang lưu trong `.paper_materials/`. |
| `lgit materials remove <kind> <filename> [-p <project>]` | Xóa một file nguyên liệu trong `.paper_materials/`. |
| `lgit orchestra status [-p <project>]` | Xem tiến độ 5 giai đoạn PaperOrchestra của dự án hiện tại. |
| `lgit orchestra prompt <outline\|plotting\|literature\|writing\|refinement>` | In ra prompt chuẩn chính thức của PaperOrchestra cho từng giai đoạn. |
| `lgit orchestra reset [-p <project>]` | Đặt lại trạng thái quy trình PaperOrchestra về giai đoạn `materials`. |

### 3.6. Kỹ năng viết báo & vẽ TikZ (`lgit skills`) và Phản biện (`lgit review`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit skills init [-p <project>]` | Khởi tạo bộ 9 kỹ năng mặc định (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`, ...) vào `<repo>/skills/`. |
| `lgit skills list [-p <project>]` | Liệt kê tất cả kỹ năng bắt buộc hiện có trong `<repo>/skills/`. |
| `lgit skills show <skill_name>` | Xem toàn bộ nội dung hướng dẫn Markdown của một skill (vd: `lgit skills show tikz_diagram`). |
| `lgit skills add <skill_name> [-f <file>\|-c <content>]` | Tạo/cập nhật custom skill riêng của repo (không ghi đè Core MCP skills). |
| `lgit skills remove <skill_name>` | Xóa một custom skill riêng của repo. |
| `lgit review import <file.md> [--name round_1_stanford.md]` | Nạp file phản biện từ Stanford Agentic Reviewer hoặc tạp chí IEEE/Scopus vào `.paper_materials/reviews/`. |
| `lgit review list [-p <project>]` | Liệt kê các vòng phản biện và trạng thái bảng **Point-by-Point Revision Matrix 4 cột**. |

### Bộ skill viết bài toàn cục (`global-skills/`)

6 skill dùng chung cho mọi dự án, cài một lần trên máy chạy agent (từ mã nguồn LeafGit):

```bash
global-skills/install-global-skills.sh          # chép vào ~/.agents/global-skills và tạo symlink cho từng agent
global-skills/verify_global_skills.py           # kiểm tra frontmatter, bản cài và symlink (cần PyYAML)
global-skills/verify_global_skills.py --live    # hỏi thêm CLI claude và agy xem có nhận skill (tốn ít quota)
```

| Skill | Việc |
|---|---|
| `paper-workflow-orchestrator` | Bắt viết theo 5 bước, nạp `proj-*` và tài liệu dự án trước |
| `academic-prose-guard` | Văn phong, khẳng định kèm số liệu, viết tắt, ký pháp LaTeX |
| `fact-and-citation-lock` | Số liệu khớp dữ liệu, không bịa trích dẫn, trình bày toán |
| `latex-figure-craft` | Float, caption, booktabs, hình vector, cỡ chữ |
| `critical-peer-reviewer` | Phản biện, kiểm tra log/PDF, chặn hack template, ghi `.paper_materials/release_gate.md` |
| `git-overleaf-release-guard` | Dọn file build, giới hạn dung lượng, ẩn danh, chặn sync khi chưa đạt |

Quy ước: repo theo chuẩn LeafGit để hình trong `images/`; repo đã dùng `image/` + `tikz_src/` (hoặc chưa có gì) theo kiểu đó. Chạy lại script cài sau khi cập nhật; bản cũ bị sửa tay được chuyển vào `~/.agents/global-skills-backup/`.

### 3.7. Chuẩn hóa repo, Git LFS & Đa thiết bị (`lgit repo`, `lgit remote`, `lgit bootstrap`, `lgit config`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit repo init [PATH] [-p <project>] [--title T] [--type paper\|thesis]` | Tạo các tệp/thư mục còn thiếu của cây chuẩn (`main.tex`, `refs.bib`, `sections/` hoặc `frontmatter/`+`chapters/`, `images/`, `others/data/`, `.paper_materials/`, `skills/`, `.gitignore`); không ghi đè tệp đã có. |
| `lgit repo check [PATH] [-p <project>] [--all] [--strict]` | Kiểm tra cấu trúc repo, tệp bí mật, đường dẫn import, tệp > 2 MB (Overleaf) và tệp > 50/100 MB chưa bật LFS; trả về mã thoát `1` khi có lỗi. |
| `lgit repo init-lfs [-p <project>]` | Tự động cấu hình `.gitattributes` cho Git LFS với các tệp lớn trong `.paper_materials/` và `others/`. |
| `lgit config [--device home-pc\|laptop] [--role primary\|secondary]` | Đặt tên thiết bị và vai trò đồng bộ Overleaf (PC ở nhà làm `primary`, Laptop làm `secondary`). |
| `lgit remote list` | Liệt kê tất cả phiên `/remote-control` đang sống trong `.paper_materials/agent_sessions/active_remotes.json`. |
| `lgit remote publish <claude\|agy\|codex> <url> [--model <id>] [--push]` | Công bố link `/remote-control` từ PC ở nhà vào repo GitHub để Laptop mở ngay 1 chạm. |
| `lgit remote open [claude\|agy\|codex] [--pull]` | Kéo link mới nhất từ GitHub và in link phiên **Claude Web / Antigravity Web / Codex Web** đang chạy trên PC ở nhà. |
| `lgit remote init-hooks [--url http://127.0.0.1:8080]` | Cài slash command `/leafgit-remote` + stdlib hook + `.claude/settings.local.json` cho repo (với bản RPM hãy truyền `--url http://127.0.0.1:8080`; mặc định của CLI là `http://localhost:8765`). |
| `lgit bootstrap <git_repo_url> [--dir <path>] [--name <tên>]` | *(Bản cài Python cục bộ)* 1 lệnh để `git clone`, đăng ký project và hydrate lịch sử phiên. *(Với bản RPM, hãy `git clone` trên host rồi chạy `lgit register`.)* |

---

## 4. Hai phương thức (2 Options) sử dụng AI Agent với LeafGit

LeafGit hỗ trợ song song **2 cách làm việc** tùy theo thói quen của bạn — cả hai đều dùng chung bộ **55 công cụ MCP chính thức**, MCP Prompt `/leafgit-remote`, chung kho `.paper_materials/` và đồng bộ lịch sử phiên thời gian thực qua WebSocket:

| Tiêu chí | Option 1: Kết nối MCP trực tiếp qua AI CLI (`ai-agents` / host) | Option 2: Dùng Chatbox MCP ngay trên Web UI (Tab 5) |
|---|---|---|
| **Cách tương tác** | Chat trực tiếp trong session `claude` CLI, `agy` CLI, hoặc `codex` CLI; chạy `lgit ps --json` (hoặc `list_projects`) để chọn dự án rồi truyền `-p <name>`; gõ **`/leafgit-remote`** để đồng bộ real-time sang Tab 5. | Chat trực quan ngay trên khung hội thoại chuẩn Claude Web / Antigravity của LeafGit Tab 5. |
| **Chọn Model** | Theo cấu hình CLI (`--model ...`). | Chọn tức thì từ **Live Model Pool** (cập nhật thời gian thực từ **Claude · Antigravity · Codex** qua nút `↻ Sync Live`). |
| **Đính kèm ảnh / file** | Kéo-thả hoặc gõ `@path` trong CLI. | **Dán ảnh chụp màn hình (`Ctrl+V`)**, kéo-thả PDF/CSV/LaTeX hoặc bấm `+ Attach` / `🖼 Image` -> tự lưu `.paper_materials/chat_attachments/` và chuyển tiếp `@path`. |
| **Remote Web Session** | Gõ `/remote-control` + `/leafgit-remote <url>` trong CLI -> tự stream từng turn sang LeafGit Tab 5 qua Hook/MCP. | Bấm `✦ Claude` / `◈ Agy` / `⬡ Codex` hoặc nút **`⚡ Setup /leafgit-remote & Hooks`** -> tự bắt URL và gắn nút **Open in Claude/Antigravity/Codex Web ↗**. |

### Option 1 — Kết nối MCP trực tiếp & `/leafgit-remote` Real-Time Sync

Với bản cài RPM (`leafgit up`), chạy `leafgit mcp-config` để in cấu hình chính xác (cổng MCP Streamable HTTP là **`http://127.0.0.1:8090/mcp`**; môi trường dev/compose là `http://localhost:8765/mcp`):

```bash
# 1. Kết nối AI CLI vào LeafGit MCP (Streamable HTTP)
claude mcp add --transport http leafgit "http://127.0.0.1:8090/mcp?agent=claude"
# Với Antigravity (agy), thêm khối JSON từ `leafgit mcp-config` vào mcp_config.json:
#   {"mcpServers": {"leafgit": {"type": "http", "url": "http://127.0.0.1:8090/mcp?agent=agy"}}}

# 2. Xem danh sách dự án đã đăng ký để chọn đúng `-p <name>`
lgit ps --json

# 3. (Tùy chọn, chạy 1 lần mỗi repo) Cài slash command /leafgit-remote & Claude Code Hooks
lgit remote init-hooks --url http://127.0.0.1:8080
```

Trong phiên `claude` / `agy` / `codex` đang sống:
1. Gõ `/remote-control` (nếu muốn dùng song song Claude Web / Antigravity Web).
2. Gõ `/leafgit-remote <url_remote_control>` (hoặc `/mcp__leafgit__leafgit-remote` qua MCP Prompt).
3. Mọi lượt hội thoại (`UserPromptSubmit`, `Stop`, `PreCompact`) và link `/remote-control` sẽ tự động stream real-time qua `POST /api/remote-sync/event` -> WebSocket `/ws/events` lên **Tab 5 LeafGit Web UI** mà không cần reload trang hay mount thư mục `/opt/...` giữa 2 container.

### Option 2 — Dùng trực tiếp Chatbox MCP trên LeafGit Web UI (Tab 5)

1. Mở **Tab `5. AI Sessions`** -> bấm **`+ New Chat Session`**.
2. Mở **Live Model Pool** trên thanh tiêu đề (bấm **`↻ Sync Live`** để kéo danh sách model mới nhất từ nhà cung cấp) và chọn model phù hợp thuộc **Claude**, **Antigravity**, hoặc **Codex**.
3. Chọn `Skill` bắt buộc (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`), dán ảnh (`Ctrl+V`) hoặc kéo-thả tài liệu thí nghiệm, rồi nhấn **Enter** để gửi thẳng qua cổng MCP / PTY đang kết nối.
4. Nếu muốn chuyển sang giao diện web gốc của nhà cung cấp, bấm **`🔗 Remote`** (hoặc gõ `/remote` trên PTY Drawer) và bấm **Detach** để phiên tiếp tục sống trên nền.

> [!TIP]
> File [AGENT.md](../AGENT.md) trong thư mục gốc đã quy định sẵn quy trình bắt buộc cho cả 2 Option: chạy `lgit ps --json` / `list_projects` để chọn đúng dự án, đọc `skills/` trước khi viết, vẽ mọi hình bằng TikZ độc lập vào `images/` qua `create_and_compile_tikz_figure`, xuất bảng 4 cột qua `apply_reviewer_revision` trước khi sửa phản biện, chạy `check_repo_layout()` trước khi sync, và gọi `log_agent_session` sau mỗi phiên làm việc.

---

## 5. Chuyển đổi từ bản cài Podman / Compose cũ sang RPM

Nếu trước đây bạn chạy LeafGit bằng `podman-compose` hoặc các named volume (`leafgit-papers`, `leafgit-config`, `leafgit-overleaf`), hãy thực hiện theo thứ tự sau để chuyển sang gói RPM mà không mất dữ liệu:

1. **Sao lưu dữ liệu từ các volume / thư mục cũ:**
   ```bash
   mkdir -p ~/leafgit-backup
   # Nếu dùng named Podman volumes (bỏ qua volume nào không tồn tại trên máy bạn):
   for vol in leafgit-papers leafgit-config leafgit-overleaf; do
     if podman volume exists "$vol"; then
       podman volume export "$vol" -o "$HOME/leafgit-backup/${vol}.tar"
     fi
   done
   ```
   *(Nếu trước đây bạn dùng bind-mount trong `docker-compose.yml`, hãy sao lưu bản sao của `./papers`, `~/.config/leafgit` và `~/.config/overleaf-cli`.)*
2. **Đưa các repo bài báo ra thư mục thường trên máy host:**
   - Giải nén hoặc sao chép từng Git repo bài báo vào thư mục sạch nằm dưới `$HOME` hoặc `/mnt` (ví dụ `~/papers/<ten-bai>`), không có khoảng trắng, không nằm trong thư mục ẩn và nằm trên phân vùng `ext4`/`btrfs`/`xfs`.
   - Nếu muốn giữ cấu hình cũ, sao chép nội dung `leafgit-config` sang `~/.config/leafgit/` và `leafgit-overleaf` sang `~/.config/overleaf-cli/` (hoặc đăng nhập lại sạch sẽ bằng nút **Sign in with Firefox** / `lgit auth github`).
3. **Tắt container Compose cũ** để tránh trùng tên container `leafgit`:
   ```bash
   podman-compose down
   ```
4. **Cài gói RPM và khởi động LeafGit mới:**
   ```bash
   sudo dnf install ./leafgit-*.noarch.rpm
   leafgit up
   ```
5. **Đăng ký lại từng repo bài báo và kiểm tra cấu trúc:**
   ```bash
   cd ~/papers/<ten-bai>
   lgit register --name <ten-bai> --overleaf-id <OVERLEAF_ID>
   lgit repo check
   ```
   Chạy `lgit ps` để xác nhận mọi dự án hiển thị trạng thái `ok`.

---

## 6. Xử lý sự cố thường gặp (Troubleshooting)

- **Web UI (`http://127.0.0.1:8080`) hoặc MCP (`http://127.0.0.1:8090/mcp`) không phản hồi:**
  Chạy `leafgit status` để kiểm tra trạng thái unit và cổng, rồi xem chi tiết lỗi bằng `leafgit logs -f`. Nếu dịch vụ đang dừng, chạy `leafgit up`.
- **`lgit register` từ chối thư mục repo:**
  Kiểm tra 4 điều kiện bắt buộc: (1) có `.git/` hoặc là Git worktree thật (không phải symlink), (2) nằm bên trong `$HOME` hoặc `/mnt` và không nằm trong thư mục ẩn bắt đầu bằng `.`, (3) đường dẫn không chứa khoảng trắng hoặc ký tự đặc biệt, (4) khi bật SELinux, thư mục nằm trên `btrfs`/`ext2`/`ext3`/`ext4`/`xfs`.
- **`lgit ps` báo trạng thái `missing` hoặc `no git`:**
  `missing` nghĩa là thư mục đó chưa được mount vào container (hoặc đã bị xóa/di chuyển trên host) — chạy lại `lgit register` trong thư mục repo (hoặc `lgit project remove <tên>` nếu đã xóa). `no git` nghĩa là thư mục tồn tại nhưng không còn hợp lệ như một Git repo.
- **Nút "Sign in with Firefox" bị khóa hoặc báo lỗi:**
  Đảm bảo đã chạy `leafgit up` trên máy host (để bật `leafgit-bridge.path` và tạo tệp `bridge/ready`), máy host đã cài `firefox` và đang ở trong phiên đồ họa (`WAYLAND_DISPLAY` hoặc `DISPLAY`). Với GitHub, bạn luôn có thể dùng `lgit auth github` và nhập mã thiết bị trên bất kỳ trình duyệt nào; với Overleaf, bạn vẫn có thể dán cookie `overleaf_session2` thủ công.
- **Bấm "Open Project…" báo thiếu `zenity`:**
  Cài `zenity` trên Fedora (`sudo dnf install zenity`), hoặc chạy `lgit register` trong terminal. Nhập đường dẫn trên Web UI cũng cần `zenity`: host hỏi bạn xác nhận trước khi mount, nếu không trả lời được thì không mở gì cả.
- **Trong Toolbx (`ai-agents`) báo không tìm thấy `leafgit` / `lgit`:**
  Tạo lại 2 symlink trỏ sang host bên trong Toolbx: `sudo ln -s /run/host/usr/bin/leafgit /usr/local/bin/leafgit` và `sudo ln -s /run/host/usr/bin/lgit /usr/local/bin/lgit`.
- **Tệp không lên Overleaf hoặc bị cảnh báo khi `lgit push` / `lgit sync`:**
  Kiểm tra xem tệp có nằm trong `others/`, `.paper_materials/`, `skills/`, bị `.gitignore` chặn, là tệp `.pdf` chưa được `\includegraphics`, hoặc là tệp văn bản vượt giới hạn **2 MB** của Overleaf hay không. Chạy `lgit repo check` để phát hiện trước khi đồng bộ.
