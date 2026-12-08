# LeafGit v1.1.0 — Tài Liệu Hướng Dẫn Sử Dụng Toàn Tập (Web UI & CLI)

Tài liệu này hướng dẫn chi tiết cách sử dụng **LeafGit v1.1.0** — nền tảng viết & phản biện bài báo khoa học LaTeX local-first tích hợp trọn bộ: **Google NotebookLM (`notebooklm-py`) Grounded Research Bridge** (gắn 1-1 mỗi paper với 1 NotebookLM riêng, đồng bộ tự động URL arXiv/DOI từ `refs.bib` & `.paper_materials/`, truy cứu kiến thức có trích dẫn + Local Q&A Cache tiết kiệm 80–95% token), **Real-Time Minor-Segment Git Diff & Per-Hunk Revert**, **Unified Auth Manager (`🔐 Accounts`)**, **Overleaf AI-Mode (Pinpoint Selection Edit + PDF.js TextLayer + Reverse SyncTeX + Hard Scope Lock)**, **Two-Tier Skills (`🔒 Core MCP Skills` + `🧩 Repo Custom Skills`)**, **Deep `/leafgit-revise` Multi-Reviewer Revision & Experiment-Gap Engine**, Dual-Mode MCP Server (**47 tools**), giao diện **Thin CLI Chatbot Shell** + bảng **⚡ Live Agent Processes**, và quy trình chuẩn **Google Research PaperOrchestra**.

---

## 1. Cấu trúc chuẩn của một Paper Repository

Mỗi repo bài báo (hoặc luận văn) tách biệt hoàn toàn **nguyên liệu nghiên cứu & cấu hình AI** (chỉ lưu trên GitHub) với **mã nguồn LaTeX** (đồng bộ 1-1 với Overleaf):

```text
paper-repo/
├── .claude/                        # Cô lập khỏi Overleaf — slash command /leafgit-remote & hooks
│   ├── commands/leafgit-remote.md  # Lệnh /leafgit-remote đồng bộ song song Claude Web & LeafGit
│   └── settings.local.json         # Hook chuẩn Claude Code (UserPromptSubmit, Stop, PreCompact)
├── .paper_materials/               # Cô lập khỏi Overleaf (chỉ lưu GitHub)
│   ├── 01_idea_summary.md          # (I) Ý tưởng & đóng góp chính
│   ├── 02_experimental_logs/       # (E) Kết quả CSV, JSON metrics, log train PyTorch/MATLAB
│   ├── 03_latex_template/          # (T) Template gốc của hội nghị/tạp chí
│   ├── 04_conference_guideline.md  # (G) Giới hạn trang, Double-Blind, format IEEE/ACM
│   ├── agent_sessions/             # Lịch sử phiên zero-conflict (records/*.json) + active_remotes.json + leafgit_hook_sync.py
│   ├── reviews/                    # Phản biện nhiều vòng (round_1_stanford.md, round_2_ieee.md) + Matrix 4 cột
│   ├── orchestra_state.json        # Trạng thái 5 bước PaperOrchestra & lịch sử AgentReview
│   └── bib_knowledge.json          # Cache metadata Semantic Scholar / Crossref / PDF trích xuất
├── skills/                         # Cô lập khỏi Overleaf — luật viết báo & vẽ hình bắt buộc cho AI
│   ├── ieee_conference.md
│   ├── acm_sigconf.md
│   ├── thesis_monograph.md
│   ├── tikz_diagram.md
│   └── leafgit_remote.md           # Skill đồng bộ real-time /leafgit-remote
├── images/                         # Đồng bộ 1-1 với Overleaf — file TikZ .tex độc lập + .pdf đã biên dịch
├── main.tex                        # Mã nguồn LaTeX chính đồng bộ Overleaf
├── sections/                       # Các mục nội dung bài báo
└── references.bib                  # Cơ sở dữ liệu trích dẫn chuẩn hóa
```

---

## 2. Hướng dẫn chi tiết Giao diện Web UI (6 Tab)

Khởi động Web UI bằng lệnh:
```bash
lgit ui --host 0.0.0.0 --port 8765
```
Sau đó mở trình duyệt tại `http://localhost:8765` (hoặc địa chỉ máy chủ của bạn).

---

### Tab 1: LaTeX IDE & Live PDF Viewer (`1. LaTeX IDE`)

Cho phép soạn thảo trực tiếp các file `.tex`, `.bib`, biên dịch tức thì bằng `pdflatex` / `xelatex` / `lualatex` ngay trên máy cục bộ (`Ctrl+S`), xem PDF trực tiếp bằng PDF.js, tìm kiếm/thay thế toàn dự án kiểu Overleaf và hiển thị chuẩn đoán lỗi biên dịch theo từng dòng.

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

Liệt kê toàn bộ **30 công cụ MCP chính thức** mà LeafGit cung cấp cho AI Agent (`git_status_and_diff`, `write_latex_file`, `compile_paper`, `create_and_compile_tikz_figure`, `apply_reviewer_revision`, `orchestra_next_step`, `read_cited_paper`, ...). Bạn có thể chọn bất kỳ tool nào, truyền tham số JSON và chạy thử trực tiếp ngay trên trình duyệt, đồng thời sao chép cấu hình kết nối cho `claude` và `agy`.

![Tab 3: MCP Server Inspector và Playground](screenshots/leafgit_mcp_server.png)

---

### Tab 4: Quản lý Tài liệu tham khảo trực quan (`4. Refs`)

Quản lý toàn bộ file `.bib` dưới dạng thẻ trực quan:
- **Tìm & đồng bộ Google Scholar BibTeX:** tìm kiếm và chuẩn hóa chuỗi BibTeX gốc từ nút `Cite -> BibTeX` của Google Scholar.
- **Liên kết 1 chạm:** bấm trực tiếp vào link **Google Scholar**, **DOI**, hoặc **Open Access PDF**.
- **Enrich Semantic Scholar & Read Paper:** làm giàu metadata (abstract, TLDR, số trích dẫn) và trích xuất nội dung PDF bài báo gốc qua `pypdf` để AI đọc kỹ trước khi viết *Introduction* / *Related Work*.
- **Verify Citations:** đối chiếu mọi lệnh `\cite{...}` trong toàn bộ file `.tex` với `.bib` để phát hiện trích dẫn thiếu hoặc thừa.

![Tab 4: Trình quản lý tài liệu tham khảo BibTeX và Google Scholar](screenshots/leafgit_references_bib.png)

---

### Tab 5: Giao diện Chat AI chuẩn Claude Web & Gemini Web (`5. AI Sessions`)

Trải nghiệm hội thoại toàn màn hình thiết kế theo chuẩn **Claude Web & Gemini Web** dành riêng cho viết bài báo khoa học:
- **Thanh bên trái (Sidebar):** nút **+ New Chat Session**, danh sách hội thoại gần đây (phân biệt bằng chấm màu terracotta cho **Claude** và xanh cyan cho **Antigravity**), cụm **Remote Web Sessions** (`✦ Claude Web` & `◈ Antigravity`), và nút sao chép nhanh endpoint MCP SSE (`?agent=claude`, `?agent=agy`).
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
- **⚡ Compact Context:** nén lịch sử cũ thành thẻ thu gọn **`⚡ Context Compacted · Summary preserved`** ngay trong dòng hội thoại, giúp tiết kiệm 70–85% token mà vẫn giữ nguyên toàn bộ quyết định quan trọng.
- **Pinned Context Files (`@file`):** ghim cố định `main.tex`, `skills/ieee_conference.md`, `.paper_materials/01_idea_summary.md` vào ngữ cảnh sống (đồng bộ qua 3 MCP tools: `get_session_context`, `compact_session_context`, `update_session_pins`).

![Giao diện Claude Session Context Summary, Pinned Files và Compaction Divider](screenshots/leafgit_claude_session_context.png)

---

### Tab 6: Quy trình PaperOrchestra, Skills & Ma trận Phản biện (`6. Orchestra`)

Bảng điều phối toàn bộ vòng đời viết báo chuẩn học thuật:
- **Thanh tiến trình 5 bước PaperOrchestra:** `0. Materials` -> `1. Outline Agent` -> `2-3. Plot & Lit` -> `4. Writing Agent` -> `5. AgentReview` (tự động tạo Git checkpoint và **Auto-Rollback** nếu điểm đánh giá bị `degradation`).
- **Kho `.paper_materials/` (Cô lập khỏi Overleaf):** tải lên file CSV/JSON log thí nghiệm, template, guideline hoặc sửa trực tiếp Markdown ngay trên Web UI.
- **Trình sửa JSON Outline & AgentReview:** duyệt cấu trúc dàn ý bài báo và theo dõi lịch sử chấm điểm qua từng vòng review nội bộ.
- **Kỹ năng viết báo & vẽ hình TikZ (`skills/`):** quản lý và chỉnh sửa trực tiếp các file luật bắt buộc (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`) mà AI phải đọc trước khi viết bài hoặc vẽ hình vào thư mục `images/`.
- **Phản biện & Ma trận giải trình 4 cột (`.paper_materials/reviews/`):** hiển thị rõ ràng từng vòng review (`round_1_stanford.md`, `round_2_ieee_tgrs.md`) theo bảng 4 cột: **Ý kiến Reviewer | Mức độ (Major/Minor) | File/Dòng sửa | Nội dung giải trình**.

![Tab 6: PaperOrchestra, kho nguyên liệu, Skills và Ma trận Phản biện 4 cột](screenshots/leafgit_paper_orchestra.png)

---

### Tab 7: Google NotebookLM 3-Pane Studio (`NotebookLM`)

Giao diện mô phỏng trực tiếp **Google NotebookLM Web UI (3 cột Sources | Chat | Studio)** gắn 1-1 với từng repo bài báo và đồng bộ thời gian thực qua WebSocket (`/ws/events`) khi Claude / Agy / Codex gọi MCP tool `notebooklm_query`:
- **Cột trái (`Sources`):** gắn kết 1-1 NotebookLM theo ID (`notebooklm_config.json`), bấm **`+ Add source`** (URL arXiv/DOI/PDF hoặc `.paper_materials/`), **`↻ Sync refs.bib`** tự trích xuất link từ `.bib` và chống trùng lặp, tick chọn nguồn đồng bộ.
- **Cột giữa (`Chat`):** thẻ tổng quan Notebook kèm 3 nút gợi ý câu hỏi nghiên cứu nhanh (`Compare baselines & metrics`, `Identify research gaps`, `Extract equations & notation`), luồng hỏi-đáp có trích dẫn nguồn, nhãn `cached` / `live`, nút **`📌 Save to Studio Note`** / **`📋 Copy`**, và thanh nhập nổi dạng pill (`Start typing...` + bộ đếm nguồn + nút gửi tròn `↑`).
- **Cột phải (`Studio`):** 4 ô tác vụ tổng hợp (`Briefing Doc`, `Baseline Matrix`, `Reviewer FAQ`, `Study Outline`) + khu **Studio Notes** lưu bền vững tại `.paper_materials/notebooklm_studio_notes.json` (tạo mới `+ Add note`, lưu từ câu trả lời Chat, xóa nhanh).

![Tab 7: Giao diện Google NotebookLM 3-Pane Studio (Sources, Chat, Studio) đồng bộ thời gian thực](screenshots/leafgit_notebooklm_studio.png)

---

## 3. Sổ tay đầy đủ các dòng lệnh CLI (`lgit`)

Toàn bộ chức năng trên Web UI đều có lệnh CLI tương ứng thông qua câu lệnh gốc `lgit`.

### 3.1. Cài đặt, Đăng nhập & Quản lý Dự án

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit login --cookie "<overleaf_session2>"` | Xác thực `overleaf-cli` bằng cookie phiên Overleaf Free. |
| `lgit project add <tên> <đường_dẫn> <overleaf_id>` | Đăng ký một repo LaTeX cục bộ liên kết với dự án Overleaf. |
| `lgit project list` | Liệt kê toàn bộ dự án LaTeX đã đăng ký và dự án đang kích hoạt. |
| `lgit project use <tên>` | Chuyển đổi sang dự án đang làm việc. |
| `lgit project remove <tên>` | Gỡ đăng ký dự án khỏi LeafGit (không xóa file trên ổ cứng). |
| `lgit status` | Xem dự án đang mở, trạng thái Git working tree và sức khỏe phiên Overleaf. |

### 3.2. Biên dịch, Đồng bộ 3-Way Git <-> Overleaf & Giám sát

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex]` | Biên dịch dự án LaTeX cục bộ bằng TeX Live. |
| `lgit pull [-p <project>] [--no-backup]` | Tự động backup Git cục bộ rồi kéo bản mới nhất từ Overleaf (tự bỏ qua `.paper_materials/` và `skills/`). |
| `lgit push [-p <project>] [-m "<msg>"] [--no-github] [--force]` | Commit thay đổi cục bộ, đẩy lên GitHub và đẩy file LaTeX (kèm hình PDF được `\includegraphics`) lên Overleaf. File đã bị người khác sửa/xóa trên Overleaf sẽ được giữ nguyên và báo lại (nên chạy `lgit sync`); `--force` để ghi đè. File `.tex` quá 2 MB bị bỏ qua và báo tên. |
| `lgit sync [-p <project>] [-d 3way\|pull\|push\|both] [-m "<msg>"] [--dry-run] [--no-github]` | Đồng bộ 2 chiều an toàn bằng thuật toán **3-way Git merge** giữa GitHub và Overleaf. |
| `lgit daemon [-i <giây>] [--once] [--no-github]` | Chạy nền Auto-Sync Daemon (mặc định 300 giây/lần). |
| `lgit monitor [-p <project>] [-n <số_sự_kiện>]` | Hiển thị dashboard trạng thái đồng bộ, đối chiếu Worktree Parity và đồ thị GitTree ngay trên terminal. |

#### Những gì không được gửi lên Overleaf

- **File bị Git bỏ qua** (`.gitignore`, `.git/info/exclude`) và chưa được track thì không bao giờ được `push`/`sync` lên Overleaf. File đã track (kể cả thêm bằng `git add -f`) vẫn được gửi.
- **Ngoại lệ:** hình PDF được `\includegraphics` vẫn được gửi dù bị ignore, vì Overleaf cần nó để biên dịch. File `.tex`/dữ liệu bị ignore mà bài báo cần thì hãy track nó (`git add -f`).
- **File đã lỡ lên Overleaf:** LeafGit không tự xóa, chỉ nêu tên (`git-ignored here but on Overleaf`). Hãy xóa tay trên Overleaf và đổi mật khẩu/token nếu file chứa bí mật.
- **Hình PDF bị ignore mà người khác thay trên Overleaf:** Git không merge được, nên mỗi lần `sync` đều báo `CONFLICT` và không bên nào bị ghi đè. Lấy bản của họ: xóa file ở máy rồi `lgit sync`. Giữ bản của bạn: `lgit push --force` (ghi đè mọi file đang bị chặn).

### 3.3. Khởi chạy Web UI & MCP Server

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit ui [--host 0.0.0.0] [--port 8765]` | Khởi động Web IDE (6 tab) đồng thời mở cổng **Dual-Mode MCP SSE** tại `/mcp/sse`. |
| `lgit mcp` | Khởi động LeafGit FastMCP server ở chế độ `stdio` truyền thống. |

### 3.4. Quản lý BibTeX, Google Scholar & Đọc Paper gốc (`lgit bib`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit bib list` | Liệt kê các mục trong `.bib` kèm liên kết Google Scholar. |
| `lgit bib search "<tên bài báo>"` | Truy vấn và lấy chuỗi BibTeX chuẩn từ Google Scholar (`Cite -> BibTeX`). |
| `lgit bib normalize` | Đồng bộ và chuẩn hóa toàn bộ file `.bib` theo nguồn Google Scholar. |
| `lgit bib enrich` | Làm giàu metadata (abstract, TLDR, citation count, open-access PDF) qua Semantic Scholar API chính thức. |
| `lgit bib read <citation_key>` | Đọc tóm tắt xác thực, TLDR và nội dung trích xuất từ PDF gốc của bài báo được trích dẫn. |
| `lgit bib verify` | Kiểm tra toàn bộ `\cite{...}` trong các file `.tex` đối chiếu với `.bib` để tránh trích dẫn ảo/thiếu. |

### 3.5. Kho nguyên liệu `.paper_materials/` & Quy trình PaperOrchestra

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit materials import <file> --category <idea\|logs\|template\|guideline>` | Nhập ý tưởng, log thí nghiệm (CSV/JSON), template LaTeX hoặc guideline hội nghị vào `.paper_materials/`. |
| `lgit materials list` | Liệt kê tất cả nguyên liệu nghiên cứu đang lưu trong `.paper_materials/`. |
| `lgit materials remove <rel_path>` | Xóa một file nguyên liệu trong `.paper_materials/`. |
| `lgit orchestra status` | Xem tiến độ 5 giai đoạn PaperOrchestra của dự án hiện tại. |
| `lgit orchestra prompt <stage>` | In ra prompt chuẩn chính thức của PaperOrchestra cho từng giai đoạn. |
| `lgit orchestra reset` | Đặt lại trạng thái quy trình PaperOrchestra về giai đoạn `materials`. |

### 3.6. Kỹ năng viết báo & vẽ TikZ (`lgit skills`) và Phản biện (`lgit review`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit skills init` | Khởi tạo bộ kỹ năng mặc định (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`) vào `<repo>/skills/`. |
| `lgit skills list` | Liệt kê tất cả kỹ năng bắt buộc hiện có trong `<repo>/skills/`. |
| `lgit skills show <skill_name>` | Xem toàn bộ nội dung hướng dẫn Markdown của một skill (vd: `lgit skills show tikz_diagram`). |
| `lgit review import <file.md> [--name round_1_stanford.md]` | Nạp file phản biện từ Stanford Agentic Reviewer hoặc tạp chí IEEE/Scopus vào `.paper_materials/reviews/`. |
| `lgit review list` | Liệt kê các vòng phản biện và trạng thái bảng **Point-by-Point Revision Matrix 4 cột**. |

### 3.7. Đa thiết bị PC ở nhà + Laptop từ xa (`lgit remote`, `lgit bootstrap`, `lgit config`, `lgit repo`)

| Lệnh CLI | Chức năng & Ví dụ |
|---|---|
| `lgit config [--device home-pc\|laptop] [--role primary\|secondary]` | Đặt tên thiết bị và vai trò đồng bộ Overleaf (PC ở nhà làm `primary`, Laptop làm `secondary`). |
| `lgit remote list` | Liệt kê tất cả phiên `/remote-control` đang sống trong `.paper_materials/agent_sessions/active_remotes.json`. |
| `lgit remote publish <claude\|agy\|codex> <url> [--model <id>] [--push]` | Công bố link `/remote-control` từ PC ở nhà vào repo GitHub để Laptop mở ngay 1 chạm. |
| `lgit remote open [claude\|agy\|codex] [--pull]` | Kéo link mới nhất từ GitHub và mở nhanh phiên **Claude Web / Antigravity Web / Codex Web** đang chạy trên PC ở nhà. |
| `lgit remote init-hooks [--url http://localhost:8765]` | **Khởi tạo 1 chạm** slash command `/leafgit-remote` (`.claude/commands/leafgit-remote.md`) + stdlib hook (`.paper_materials/agent_sessions/leafgit_hook_sync.py`) + `.claude/settings.local.json` cho kiến trúc 2 container (`ai-agents` -> `leafgit`), **không cần mount `~/.claude` hay `/opt/...`**. |
| `lgit bootstrap <git_repo_url> [--dir <path>] [--name <tên>]` | **1 lệnh duy nhất trên Laptop:** tự `git clone`, đăng ký project, hydrate toàn bộ lịch sử chat từ PC và hiển thị link `/remote-control` đang sống. |
| `lgit repo init-lfs` | Tự động cấu hình `.gitattributes` cho Git LFS trên ảnh/PDF/CSV trong `.paper_materials/`. |

---

## 4. Hai phương thức (2 Options) sử dụng AI Agent với LeafGit

LeafGit hỗ trợ song song **2 cách làm việc** tùy theo thói quen của bạn — cả hai đều dùng chung bộ **36 công cụ MCP chính thức**, MCP Prompt `/leafgit-remote`, chung kho `.paper_materials/` và đồng bộ lịch sử phiên thời gian thực qua WebSocket:

| Tiêu chí | Option 1: Kết nối MCP trực tiếp qua AI CLI (`ai-agents` container) | Option 2: Dùng Chatbox MCP ngay trên Web UI (Tab 5) |
|---|---|---|
| **Cách tương tác** | Chat trực tiếp trong session `claude` CLI, `agy` CLI, hoặc `codex` CLI; gõ **`/leafgit-remote`** để đồng bộ real-time sang Tab 5 song song với `/remote-control`. | Chat trực quan ngay trên khung hội thoại chuẩn Claude Web / Antigravity của LeafGit Tab 5. |
| **Chọn Model** | Theo cấu hình CLI (`--model ...`). | Chọn tức thì từ **Live Model Pool** (cập nhật thời gian thực từ **Claude · Antigravity · Codex** qua nút `↻ Sync Live`). |
| **Đính kèm ảnh / file** | Kéo-thả hoặc gõ `@path` trong CLI. | **Dán ảnh chụp màn hình (`Ctrl+V`)**, kéo-thả PDF/CSV/LaTeX hoặc bấm `+ Attach` / `🖼 Image` -> tự lưu `.paper_materials/chat_attachments/` và chuyển tiếp `@path`. |
| **Remote Web Session** | Gõ `/remote-control` + `/leafgit-remote <url>` trong CLI -> tự stream từng turn sang LeafGit Tab 5 qua Hook/MCP. | Bấm `✦ Claude` / `◈ Agy` / `⬡ Codex` hoặc nút **`⚡ Setup /leafgit-remote & Hooks`** -> tự bắt URL và gắn nút **Open in Claude/Antigravity/Codex Web ↗**. |

### Option 1 — Kết nối MCP trực tiếp & `/leafgit-remote` Real-Time Sync (`ai-agents` -> `leafgit`)

Khi container `leafgit` đang chạy `lgit ui` tại `http://localhost:8765`, đăng ký cổng MCP SSE từ bên trong container `ai-agents`:

```bash
# 1. Kết nối AI CLI vào LeafGit MCP SSE
claude mcp add --transport sse leafgit http://localhost:8765/mcp/sse?agent=claude
agy mcp add leafgit "http://localhost:8765/mcp/http?agent=agy"   # agy dùng Streamable HTTP, không dùng SSE
codex mcp add --transport sse leafgit http://localhost:8765/mcp/sse?agent=codex

# 2. (Tùy chọn, chạy 1 lần mỗi repo) Cài slash command /leafgit-remote & stdlib Claude Code Hooks
#    Hoặc bấm nút "⚡ Setup /leafgit-remote & Hooks" trên Tab 5 Web UI
lgit remote init-hooks --url http://localhost:8765
```

Trong phiên `claude` / `agy` / `codex` đang sống:
1. Gõ `/remote-control` (nếu muốn dùng song song Claude Web / Antigravity Web).
2. Gõ `/leafgit-remote <url_remote_control>` (hoặc `/mcp__leafgit__leafgit-remote` qua MCP Prompt).
3. Mọi lượt hội thoại (`UserPromptSubmit`, `Stop`, `PreCompact`) và link `/remote-control` sẽ tự động stream real-time qua `POST /api/remote-sync/event` -> WebSocket `/ws/events` lên **Tab 5 LeafGit Web UI** mà không cần reload trang hay mount thư mục `/opt/...` giữa 2 container!

### Option 2 — Dùng trực tiếp Chatbox MCP trên LeafGit Web UI (Tab 5)

1. Mở **Tab `5. AI Sessions`** -> bấm **`+ New Chat Session`**.
2. Mở **Live Model Pool** trên thanh tiêu đề (bấm **`↻ Sync Live`** để kéo danh sách model mới nhất từ nhà cung cấp) và chọn model phù hợp thuộc **Claude**, **Antigravity**, hoặc **Codex**.
3. Chọn `Skill` bắt buộc (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`), dán ảnh (`Ctrl+V`) hoặc kéo-thả tài liệu thí nghiệm, rồi nhấn **Enter** để gửi thẳng qua cổng MCP / PTY đang kết nối.
4. Nếu muốn chuyển sang giao diện web gốc của nhà cung cấp, bấm **`🔗 Remote`** (hoặc gõ `/remote` trên PTY Drawer) và bấm **Detach** để phiên tiếp tục sống trên nền.

> [!TIP]
> File [AGENT.md](../AGENT.md) trong thư mục gốc đã quy định sẵn quy trình bắt buộc cho cả 2 Option: đọc `skills/` trước khi viết, vẽ mọi hình bằng TikZ độc lập vào `images/` qua `create_and_compile_tikz_figure`, xuất bảng 4 cột qua `apply_reviewer_revision` trước khi sửa phản biện, và gọi `log_agent_session` sau mỗi phiên làm việc.

