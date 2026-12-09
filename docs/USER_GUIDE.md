# LeafGit v1.4.2 — Tài Liệu Hướng Dẫn Sử Dụng Toàn Tập (Web UI & CLI)

Tài liệu này hướng dẫn chi tiết cách sử dụng **LeafGit** — nền tảng viết & phản biện bài báo khoa học LaTeX local-first tích hợp trọn bộ: **gói RPM cài trong Fedora Toolbx** (`lgit` / `leafgit`), **Google NotebookLM (`notebooklm-py`) Grounded Research Bridge** (gắn 1-1 mỗi paper với 1 NotebookLM riêng, đồng bộ tự động URL arXiv/DOI từ `refs.bib` & `.paper_materials/`, truy cứu kiến thức có trích dẫn + Local Q&A Cache), **Real-Time Minor-Segment Git Diff & Per-Hunk Revert**, **Unified Auth Manager (`🔐 Accounts`)**, **Overleaf AI-Mode (Pinpoint Selection Edit + PDF.js TextLayer + Reverse SyncTeX + Hard Scope Lock)**, **Two-Tier Skills (`🔒 Core MCP Skills` + `🧩 Repo Custom Skills`)**, **Deep `/leafgit-revise` Multi-Reviewer Revision & Experiment-Gap Engine**, **Dual-Mode MCP Server (61 công cụ)** qua Streamable HTTP / SSE / `stdio`, giao diện **Thin CLI Chatbot Shell** + bảng **⚡ Live Agent Processes**, kiểm tra cấu trúc chuẩn (`lgit repo init` / `lgit repo check`), và quy trình chuẩn **Google Research PaperOrchestra**.

---

## Bắt đầu nhanh

> Kiến trúc hệ thống đầy đủ: [`ARCHITECTURE.md`](ARCHITECTURE.md). Cây thư mục chuẩn: [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md). Cài đặt chi tiết: [mục 3](#cài-đặt-trong-toolbx).

### Một lần trên mỗi máy

```bash
toolbox enter ai-agents                   # toolbox chứa claude, agy
sudo dnf install ./leafgit-*.noarch.rpm
lgit up                                   # Web UI: http://127.0.0.1:8765
```

Mở Web UI → **Accounts** → **Sign in with Firefox** cho GitHub, Overleaf và NotebookLM. Kết nối agent bằng cấu hình mà `lgit mcp-config` in ra. Sau khi khởi động lại máy, chạy lại `lgit up`.

### Một lần cho mỗi bài

Tạo sẵn project Overleaf (và notebook nếu dùng) bằng tay, rồi:

```bash
cd ~/papers/ten-bai
lgit repo init --title "Tên bài"     # luận văn: thêm --type thesis
lgit register --name ten-bai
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
| Updates | Version đang chạy, release mới nhất, **Check now** |

**Cập nhật:** Web UI hỏi GitHub tối đa một lần mỗi ngày; có bản mới thì nút ⚙ hiện chấm vàng. Trong terminal của toolbox chạy `lgit update`: tải RPM, kiểm sha256, gọi `sudo dnf install` (hỏi mật khẩu toolbox) rồi khởi động lại server. `lgit update --check` chỉ xem.

**TeX Live:** không khóa phiên bản. `lgit update` nâng luôn các gói `texlive*` của toolbox lên bản mới nhất mà Fedora phát hành (`--no-tex` để bỏ qua), và Settings → Updates báo khi có gói đang chờ. Năm TeX Live mới hơn chỉ đến cùng toolbox Fedora mới hơn. Sau khi cập nhật, bố cục bài có thể khác: biên dịch và xem lại trước khi nộp.

## 2. Hướng dẫn chi tiết Giao diện Web UI (7 Tab)

- Khởi động bằng `lgit up`, mở **`http://127.0.0.1:8765`** (MCP HTTP tại `/mcp`). Dừng bằng `lgit down`, xem log bằng `lgit logs -f`.
- Chạy ở tiền cảnh (khi phát triển): `lgit ui`.

#### Bố cục: thanh điều hướng bên trái, cây tệp, chế độ xem

- **Thanh trái (rail):** thay cho hàng tab phía trên. Mỗi mục là một biểu tượng, rê chuột để xem tên. Các tab liên quan gộp thành 4 mục: **IDE**, **Git & Sync**, **Research** (References, NotebookLM), **Agents** (Sessions, Orchestra, Issues, Memory, MCP). Mục gộp mở menu nhỏ bên phải; `Esc` hoặc bấm ra ngoài để đóng.
- **Ẩn/hiện thanh trái:** nút ☰ ở góc trên trái hoặc `Ctrl+\`.
- **Cây tệp (IDE):** kéo thanh dọc giữa cây tệp và trình soạn thảo để đổi độ rộng; nút **Files** trên thanh công cụ IDE hoặc `Ctrl+B` để ẩn/hiện.
- **Chế độ xem kiểu Overleaf:** nhóm nút **LaTeX | Both | PDF** ở góc phải thanh công cụ IDE: chỉ trình soạn thảo, chia đôi (kéo thanh giữa để đổi tỉ lệ), hoặc chỉ PDF. Thu phóng PDF, compile và các nút khác vẫn dùng bình thường.
- Độ rộng cây tệp, tỉ lệ chia, chế độ xem và trạng thái ẩn/hiện được nhớ theo trình duyệt (localStorage); nếu trình duyệt chặn lưu trữ thì bố cục vẫn chạy, chỉ không được nhớ.

---

### Tab 1: LaTeX IDE & Live PDF Viewer (`1. LaTeX IDE`)

Cho phép soạn thảo trực tiếp các file `.tex`, `.bib`, biên dịch tức thì bằng `pdflatex` / `xelatex` / `lualatex` ngay trên máy cục bộ (`Ctrl+S`), xem PDF trực tiếp bằng PDF.js, tìm kiếm/thay thế toàn dự án kiểu Overleaf và hiển thị chẩn đoán lỗi biên dịch theo từng dòng. Nút **Open Project…** mở hộp chọn thư mục để đăng ký repo.

#### 1.1. Trình soạn thảo CodeMirror & Live PDF
![Tab 1: LaTeX IDE và trình xem PDF trực tiếp](screenshots/leafgit_ide_pdf.png)

#### 1.2. Tìm kiếm, Grep toàn dự án & Thay thế (`Find / Grep / Replace`)
Nhấn biểu tượng kính lúp (`Find/Grep`) trên thanh công cụ để tìm chuỗi trong toàn bộ file `.tex` / `.bib` hoặc thay thế nhanh trong file đang mở.
![Tìm kiếm toàn dự án và thay thế kiểu Overleaf](screenshots/leafgit_find_grep.png)

#### 1.3. Chẩn đoán lỗi biên dịch trực quan (`Compile Diagnostics`)
Khi có macro chưa khai báo hoặc lỗi cú pháp LaTeX, hệ thống phân tích log `pdflatex` và báo chính xác dòng lỗi ngay dưới khung editor.
![Chẩn đoán lỗi biên dịch LaTeX trực quan](screenshots/leafgit_compile_error.png)

#### 1.4. Trình soạn TikZ có xem trước (`📐 TikZ`)
Nút `📐 TikZ` trên thanh của editor mở cửa sổ soạn hình TikZ cho file `.tex` đang mở.

- LeafGit tìm các khối `tikzpicture`, `tikzcd` và pgfplots (khối trong dòng chú thích `%` bị bỏ qua). Khối nằm dưới con trỏ được chọn sẵn; chọn mục `+ New block at cursor` để vẽ khối mới từ mẫu.
- Sửa code ở khung trái; khoảng 0,7 giây sau khi bạn ngừng gõ, khối được biên dịch riêng bằng TeX Live (`pdflatex`, không bật shell-escape, tối đa 30 giây) và ảnh hiện ở khung phải. Lỗi LaTeX hiện ngay dưới ảnh, ảnh tốt gần nhất được giữ lại. Các dòng `\usetikzlibrary` / `\usepgfplotslibrary` của tài liệu được dùng lại cho bản xem trước.
- Hàng nút phía trên là bộ mẫu: node chữ nhật/tròn, mũi tên, đường cong, lưới, trục, `tikzcd`, pgfplots. Bấm một nút để thêm đoạn mã vào đúng chỗ (trước `\end{tikzpicture}`).
- `Replace block in document` thay khối cũ tại chỗ (nếu khối đã bị đổi trong editor thì báo và không ghi); `Insert into document` chèn khối mới tại con trỏ. Việc chèn chỉ sửa nội dung editor, bạn vẫn lưu và biên dịch như thường lệ.
#### 1.4. Tính năng kiểu LaTeX Workshop (thanh nhỏ dưới tên file)
- **☰ Outline**: mở khung bên phải editor liệt kê section, hình, bảng và label (lọc theo Sections / Figures / Labels / All); bấm một dòng để nhảy tới file và dòng đó. Outline đọc file đã lưu; bấm ↻ sau khi lưu.
- **Problems** (khung dưới PDF): sau mỗi lần biên dịch, đọc `.log` và liệt kê lỗi, cảnh báo, hộp tràn kèm `file:dòng`; lọc bằng các nút và bấm một dòng để nhảy tới nguồn. Cùng dữ liệu có ở CLI `lgit latex problems` (mã thoát 1 nếu có lỗi).
- **⇄ PDF** (hoặc `Ctrl+Alt+J`): tìm dòng đang đặt con trỏ trong PDF (SyncTeX) và tô sáng vài giây. Chiều ngược lại: nháy đúp lên PDF để nhảy về nguồn. Máy không có `synctex` hoặc chưa biên dịch thì chỉ hiện thông báo lý do, các tính năng khác vẫn chạy.
- **Gợi ý khi gõ**: gõ `\` cho lệnh, `\begin{` cho môi trường, `\ref{` cho label và `\cite{` cho khóa trong `.bib` của dự án (`Ctrl+Space` để gọi lại). Cần tải được thư viện CodeMirror từ CDN; không có mạng thì ô soạn thảo vẫn dùng được nhưng không có gợi ý.
- **Words: N**: số từ của phần văn bản (bỏ toán, lệnh, trích dẫn, chú thích); rê chuột để xem theo từng file, bấm để xem trong thông báo. CLI: `lgit latex wordcount`.
- **Auto-compile** (mặc định tắt): bật thì 2 giây sau khi bạn ngừng gõ, LeafGit lưu và biên dịch như `Ctrl+S`.
- Agent đọc được cùng dữ liệu qua MCP: `latex_outline`, `latex_problems`, `latex_word_count` (chỉ đọc).

---

### Tab 2: Giám sát Git & Đồng bộ Overleaf (`2. Git & Sync`)

Hiển thị **Git Diff** trực quan, cây lịch sử commit (**GitTree**), trạng thái đồng bộ 3 chiều (**3-Way Sync** không ghi đè mất dữ liệu), đối chiếu **Worktree Parity** giữa Local Git và Overleaf, cùng luồng sự kiện WebSocket thời gian thực (`Event Log`). Thẻ **GitHub Commit & Push** liệt kê các file đã đổi (mỗi file một ô chọn, mặc định chọn hết): gõ commit message rồi nhấn **Commit** (chỉ commit), **Commit & Push** (commit rồi đẩy lên GitHub) hoặc **Push (N)** (đẩy N commit chưa lên GitHub). Nút Push tắt khi không có `origin` hoặc không còn gì để đẩy. Commit thành công mà push lỗi thì commit vẫn giữ và thông báo nêu lý do. Push không bao giờ `--force` và không động đến Overleaf (dùng **Sync** cho Overleaf).

Cuối tab có thẻ **LeafGit for VS Code**: tải gói `.vsix` từ chính server này (`/api/vscode/extension.vsix`), cài bằng `code --install-extension <tên>.vsix`, rồi nhấn liên kết **open in VS Code** (`vscode://leafgit.leafgit/open?server=...`) để extension dùng địa chỉ server này (VS Code hỏi xác nhận trước khi đổi).

![Tab 2: Giám sát Git Diff, GitTree và WebSocket Event Log](screenshots/leafgit_git_sync.png)

#### Extension VS Code (`vscode-extension/`)

Extension là một giao diện thứ tư trên cùng server đang chạy (`lgit up`); nó **chỉ gọi HTTP API của server**, không nói chuyện trực tiếp với Overleaf hay GitHub.

- Thanh bên **LeafGit** có 5 khung: **Project files** (cây file tại bất kỳ nhánh, tag hoặc commit; mở chỉ-đọc), **Changes** (file khác HEAD, mở diff; nút Commit), **History** (mỗi commit liệt kê file đổi, mở diff với commit cha), **Branches** (đổi nhánh, tạo nhánh) và **GitHub** (repo, issue, pull request qua `gh` đã đăng nhập trên server).
- Lệnh: `LeafGit: Sync now` (chạy thử trước, rồi hỏi xác nhận), `Compile`, `Open PDF`, `New GitHub issue`, `New GitHub pull request`.
- Cài đặt `leafgit.serverUrl` (mặc định `http://127.0.0.1:8765`). Nếu server đặt `LEAFGIT_AUTH_TOKEN`, chạy `LeafGit: Set server token`: token nằm trong SecretStorage của VS Code.
- Đổi nhánh, commit, tạo issue/PR đều hỏi bằng hộp thoại xác nhận. **Không có** thao tác hủy thay đổi, xóa file/nhánh, `push --force`, liên kết/mở khóa Overleaf hay quản lý server.
- Server chạy trên PC, VS Code trên laptop: dùng `lgit connect <tên>` rồi trỏ `leafgit.serverUrl` tới cổng của relay.
- Tự đóng gói gói `.vsix` (không cần mạng): `curl -o leafgit.vsix http://127.0.0.1:8765/api/vscode/extension.vsix`, hoặc `npx @vscode/vsce package` trong `vscode-extension/` nếu bạn muốn dùng vsce.

---

### Tab 3: Kiểm thử MCP Server (`3. MCP`)

Liệt kê toàn bộ **61 công cụ MCP chính thức** mà LeafGit cung cấp cho AI Agent (`list_projects`, `check_repo_layout`, `init_repo_layout`, `git_status_and_diff`, `write_latex_file`, `compile_project`, `create_and_compile_tikz_figure`, `apply_reviewer_revision`, `orchestra_get_stage_prompt`, `read_cited_paper`, `notebooklm_query`, ...). Bạn có thể chọn bất kỳ tool nào, truyền tham số JSON và chạy thử trực tiếp ngay trên trình duyệt, đồng thời sao chép cấu hình kết nối cho `claude`, `agy` và `codex`.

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
- **Định dạng câu trả lời** (NotebookLM, chat AI, Studio Notes): tiêu đề `#`–`######`, **đậm**, *nghiêng*, ~~gạch~~, danh sách lồng và đánh số, danh sách việc `[ ]`/`[x]`, bảng có căn lề, trích dẫn `>`, đường kẻ, liên kết (chỉ http/https), khối mã có nhãn ngôn ngữ và nút **Copy**, công thức `$…$` và `$$…$$` (KaTeX), và tên file trong dấu huyền như `main.tex` hiện thành nút bấm mở file trong IDE. Mọi nội dung được thoát ký tự HTML trước khi hiển thị.
- **Hỏi và chờ trả lời:** câu hỏi gửi đi tức thì: ô nhập được xóa và câu hỏi hiện ngay trong khung chat, kèm ba chấm nhấp nháy trong lúc NotebookLM đọc nguồn. Gửi tiếp được nhiều câu, chúng được trả lời lần lượt. Câu lỗi hiện lý do và nút **Try again**.
- **Cột phải (`Studio`):** 4 ô tác vụ tổng hợp (`Briefing Doc`, `Baseline Matrix`, `Reviewer FAQ`, `Study Outline`) + khu **Studio Notes** lưu bền vững tại `.paper_materials/notebooklm_studio_notes.json` (tạo mới `+ Add note`, lưu từ câu trả lời Chat, xóa nhanh).

![Tab 7: Giao diện Google NotebookLM 3-Pane Studio (Sources, Chat, Studio) đồng bộ thời gian thực](screenshots/leafgit_notebooklm_studio.png)

---

## 3. Sổ tay đầy đủ các dòng lệnh CLI (`leafgit` & `lgit`)

Toàn bộ chức năng trên Web UI đều có lệnh CLI tương ứng thông qua `lgit` (`leafgit` là tên khác của cùng lệnh đó).

### Cài đặt trong Toolbx

Tải `leafgit-<version>-1.noarch.rpm` từ **GitHub Releases** và cài **bên trong** toolbox của agent. Không cài gì lên host.

```bash
toolbox enter ai-agents
sudo dnf install ./leafgit-*.noarch.rpm
```

- **Server:** `lgit up [--port N]`, `lgit down` (chờ sync đang chạy), `lgit info` (phiên bản LeafGit, TeX Live, plugin, công cụ, agent; xem được cả ở **Settings → Info**), `lgit logs [-f]`. Chỉ nghe trên `127.0.0.1`. Không tự bật khi khởi động máy.
- **Đường dẫn:** toolbox thấy `/home`, `/mnt`, `/run/media` giống host, nên không cần mount.
- **Cách ly:** toolbox **không phải sandbox**. Web IDE, terminal và biên dịch LaTeX có mọi quyền của user bạn.
- **Đăng nhập (`🔐 Accounts`):**
  - **GitHub:** chỉ qua `gh auth login` (dùng chính phiên `gh` của bạn). Bấm **Sign in with Firefox** hoặc chạy `lgit auth github` (`--logout` để đăng xuất, đăng xuất cả `gh`).
  - **Overleaf & NotebookLM:** **Sign in with Firefox** mở Firefox của host với profile riêng (`~/.local/share/leafgit/firefox`). Overleaf còn có thể dán cookie `overleaf_session2`.
- **Gỡ cài đặt:**
  ```bash
  lgit down
  /usr/share/leafgit/global-skills/install-global-skills.sh --uninstall   # nếu đã cài skill
  sudo dnf remove leafgit        # gỡ luôn các gói đi kèm
  ```
  dnf không đụng vào home. Muốn xóa cả cấu hình và phiên đăng nhập: `rm -rf ~/.config/leafgit ~/.local/share/leafgit ~/.config/overleaf-cli`.

### 3.1. Đăng nhập, Đăng ký & Quản lý Dự án

| Lệnh CLI | Chức năng & Tùy chọn |
|---|---|
| `lgit register [PATH] [--name N] [--overleaf-id ID]` | Đăng ký Git repo chứa thư mục này vào LeafGit. |
| `lgit unregister [PATH]` | Bỏ dự án khỏi LeafGit (không xóa tệp). |
| `lgit ps [--json]` | Liệt kê tất cả dự án đã đăng ký như `podman ps`: tên (`*` là dự án đang chọn), trạng thái (`ok`\|`missing`\|`no git`), nhánh Git, số tệp thay đổi, trạng thái liên kết Overleaf, đường dẫn. Dùng `--json` cho script/AI agent. |
| `lgit auth status` | Xem trạng thái đăng nhập GitHub (`gh`) và Overleaf (đã ẩn giá trị nhạy cảm). |
| `lgit auth github [--logout]` | Đăng nhập GitHub bằng `gh auth login` (device flow) để Git dùng chung, hoặc đăng xuất với `--logout`. |
| `lgit plugin list` / `update [tên]` / `reset <tên>` | Xem, cập nhật plugin `overleaf` và `notebooklm` theo dự án gốc (hỏi trước khi cài), hoặc quay về bản đi kèm. |
| `lgit --version` (`-V`) | Xem phiên bản LeafGit đang dùng. |
| `lgit auth overleaf` / `lgit auth notebooklm` | Mở Firefox để bạn đăng nhập, lưu phiên khi dùng được. |
| `lgit auth overleaf --cookie "<cookie>"` | Lưu cookie `overleaf_session2` và cập nhật trạng thái kết nối Overleaf. |
| `lgit login --cookie "<overleaf_session2>"` | Xác thực trực tiếp `overleaf-cli` bằng cookie phiên Overleaf Free. |
| `lgit project add <tên> <đường_dẫn> --overleaf-id <id> [--main-tex main.tex] [--engine pdflatex]` | Đăng ký dự án trực tiếp vào registry . |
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
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex\|latexmk] [--clean]` | Biên dịch dự án LaTeX cục bộ bằng TeX Live; `--clean` xoá file build cũ (`.aux`, `.bbl`...) rồi dịch lại từ đầu. |
| `lgit clean [-p <project>]` | Xoá file build (cache) mà không dịch, như "Clear cache" của Overleaf. |
| `lgit compile [-p <project>] [-e pdflatex\|xelatex\|lualatex\|latexmk]` | Biên dịch dự án LaTeX cục bộ bằng TeX Live. |
| `lgit latex outline\|problems\|wordcount [-p <project>]` | Outline (section, hình, bảng, label), lỗi/cảnh báo của lần biên dịch cuối, đếm từ. |
| `lgit pull [-p <project>] [--no-backup]` | Tự động backup Git cục bộ rồi kéo bản mới nhất từ Overleaf (giữ nguyên `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` và tệp bị `.gitignore`). |
| `lgit git commit [file...] -m "<msg>" [--push] [-p <project>]` | Chỉ commit trên máy (không gửi gì lên Overleaf). Có `file...` thì chỉ commit các file đó, phần còn lại giữ nguyên. `--push` đẩy luôn nhánh lên GitHub. Báo còn bao nhiêu commit chưa lên GitHub. |
| `lgit git push [-p <project>]` | Đẩy nhánh hiện tại lên `origin` (`push -u`, không bao giờ `--force`, không hỏi mật khẩu). Từ chối khi HEAD tách rời hoặc chưa có `origin`; mật khẩu trong URL bị che khỏi thông báo lỗi. `lgit status` cho biết số commit cần đẩy/kéo. |
| `lgit push [-p <project>] [-m "<msg>"] [--no-github] [--force]` | Commit thay đổi cục bộ, đẩy lên GitHub và đẩy file LaTeX (kèm hình PDF được `\includegraphics`) lên Overleaf; bỏ qua tệp bị `.gitignore`, `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`. File đã bị sửa/xóa trên Overleaf được giữ nguyên và báo lại (nên chạy `lgit sync`; `--force` để ghi đè). File văn bản > 2 MB bị bỏ qua và báo tên. |
| `lgit sync [-p <project>] [-d 3way\|pull\|push\|both] [-m "<msg>"] [--dry-run] [--no-github]` | Đồng bộ 2 chiều an toàn bằng thuật toán **3-way Git merge** giữa GitHub và Overleaf. |
| `lgit export-zip [-o <file.zip>] [-p <project>]` | Đóng gói nguồn và hình thành zip để tải tay lên Overleaf (không gồm `others/`, ghi chú agent, file bị Git bỏ qua, file ẩn). Mặc định lưu ở `~/Downloads`. |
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
| `lgit ui [--host 127.0.0.1] [--port 8765]` | Khởi động Web IDE (7 tab) đồng thời mở cổng MCP Streamable HTTP (`/mcp`, `/mcp/http`) và SSE (`/mcp/sse`). |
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

7 skill dùng chung cho mọi dự án (6 skill viết bài cùng `/ask`), cài một lần trên máy chạy agent (từ mã nguồn LeafGit):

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
| `lgit remote init-hooks [--url http://localhost:8765]` | Cài slash command `/leafgit-remote` + stdlib hook + `.claude/settings.local.json` cho repo. |
| `lgit bootstrap <git_repo_url> [--dir <path>] [--name <tên>]` | 1 lệnh để `git clone`, đăng ký project và hydrate lịch sử phiên. |

---

### 3.8. Làm việc trên laptop, chạy trên PC ở nhà (SSH)

PC và laptop cài LeafGit giống nhau trong toolbox. Mã nguồn, TeX Live, Git, plugin và agent chạy trên PC; laptop chỉ hiện giao diện. Hai máy nối qua Tailscale hoặc ZeroTier của bạn, đăng nhập SSH bằng khóa.

| Máy | Lệnh | Việc |
|---|---|---|
| PC | `lgit serve on` / `off` | Bật / tắt chế độ server (bắt buộc token) |
| PC | `lgit serve status` | Liệt kê điều kiện còn thiếu (sshd, linger, tmux), không tự sửa |
| PC | `lgit serve open` | Mở giao diện trên chính PC |
| Laptop | `lgit connect scan` | Quét máy trên Tailscale / ZeroTier |
| Laptop | `lgit connect add <tên>` | Lưu server (từ danh sách quét, hoặc `--address`, `--user`) |
| Laptop | `lgit connect <tên>` | Mở đường hầm và giao diện (cổng 8801 trở đi) |
| Laptop | `lgit connect list`, `stop <tên>`, `remove <tên>` | Xem, ngắt, xóa |

- Chạy `lgit serve on` từ terminal thường, không phải terminal trong Web UI.
- Nút tên project trên header liệt kê **This machine** và từng server. Ở server, header đổi màu và ghi tên máy. Project đang chọn trên server dùng chung cho mọi người đang mở.
- Terminal và agent chạy trong tmux trên PC: gập laptop, mất mạng hay khởi động lại server thì job vẫn chạy; PC ngủ hoặc khởi động lại thì không. Qua SSH: `tmux -L leafgit ls`, `tmux -L leafgit attach -t <phiên>`.
- `lgit down` và gỡ cài đặt không tắt phiên tmux đang chạy (`tmux -L leafgit kill-server` để tắt).
- Đứt đường hầm thì trang báo lỗi, không chạy thay trên laptop; đường hầm tự nối lại. **Disconnect** / `lgit connect stop` thì giữ nguyên trạng thái ngắt. Khóa SSH có mật khẩu mà không có ssh-agent thì không tự nối được.
- Đăng nhập Overleaf/NotebookLM khi đang ở server (Settings → Accounts, hoặc `lgit connect login <tên> overleaf|notebooklm`): Firefox mở trên laptop với profile trống, xóa sau khi xong; cookie đi qua SSH, được kiểm tra và chỉ lưu trên PC. Hai máy cần cùng phiên bản.
- Thêm project trên server: để trống đường dẫn, bấm **Open Project...** rồi chọn thư mục (repo Git được đánh dấu; thư mục ẩn thì gõ đường dẫn).
- Khi bật chế độ server, MCP qua HTTP trên PC cần `Authorization: Bearer <token>`; MCP stdio không đổi.
- Ai SSH được vào PC thì dùng được, và giao diện có terminal, nên coi quyền đó như quyền shell.

### 3.9. Tạo bài mới (`lgit new`)

`lgit new <tên> (--template article|ieee|thesis | --from-overleaf <ID>) [--parent <thư mục>] [--with-memory|--no-memory]`, hoặc nút **+ New Project**.

- Template của bạn đặt ở `~/.config/leafgit/templates/<tên>/` được ưu tiên hơn bản đi kèm; `@TITLE@` trong file `.tex` được thay bằng tên bài.
- Commit đầu trên `main`, làm việc trên `dev`. Cấu trúc: `sections/`, `.paper_materials/`, `others/raw_outputs/`, `images/exp/`; với memory có thêm `AGENTS.md` và `.agents/{skills,memory,issues}` (không bao giờ lên Overleaf).
- LeafGit không tạo và không tự liên kết project Overleaf. `--from-overleaf` chỉ chép file; sau đó bạn chạy `lgit link overleaf <ID> -p <tên>`.
- Template `ieee` để phần thư mục tham khảo ở dạng chú thích; bỏ chú thích khi đã có trích dẫn.

### 3.10. Revision Ticket (`lgit issue`)

Mỗi nhận xét là một file `.agents/issues/REV-xxx.md`. Giữ nguyên ba tiêu đề trong file.

| Lệnh | Việc |
|---|---|
| `lgit issue list [--status] [--source]` | Danh sách |
| `lgit issue new --source … --type … --target "file#L1-L9" [--request --conflicts-with --depends-on]` | Tạo (`minor-wording`, `major-method`, `new-exp`, `figure`) |
| `lgit issue show <ID> [--diff]` | Chi tiết, kèm diff theo từ của commit sửa |
| `lgit issue approve <ID>`, `reject <ID> --note …` | Chỉ chạy trong terminal |
| `lgit issue export-rebuttal [--with-latexdiff <commit>]` | Ra `response_to_reviewers.tex` (và `manuscript_diff.tex`) |

- Trạng thái: `open`/`blocked` → `in_progress` → `needs_review` → `resolved`. Agent (MCP `leafgit_issue_*`) chỉ nộp tới `needs_review`.
- Ticket có conflict bị khóa cho tới khi bạn viết mục **Hướng dẫn sửa** (trong file hoặc ở tab Issues).
- Thư rebuttal chỉ lấy phản hồi của ticket `resolved`; văn bản được escape nên công thức LaTeX trong phản hồi in ra nguyên chữ.
- Tab **Issues**: lọc, cảnh báo đỏ khi conflict, bôi đen dòng LaTeX rồi bấm **+ Ticket**, xem diff cạnh PDF, **Approve** / **Request Changes**.
- Đây là rào quy trình, không phải rào bảo mật: agent có terminal vẫn sửa được file.

### 3.10b. Chat với agent: `/ask`

Agent trong chat (tab **Sessions**) **không bị chặn quyền nào**: nó sửa file, chạy lệnh, dùng mạng như agent chạy trong terminal. Mỗi lượt chat sửa file đều hiện diff với nút **Undo** để quay lại.

- Gõ bình thường: agent làm điều bạn nhờ (sửa, build, tìm lỗi...).
- `/ask <câu hỏi>`: AI chỉ trả lời, không sửa file nào. Skill `ask` nằm trong bộ skill toàn cục (mục 3.7).
- `/fix` đã bỏ; bản cũ để lại skill `fix` thì `install-global-skills.sh` tự xoá.
- Chỉ phiếu sửa bài (`.agents/issues/`) được giữ nguyên: duyệt/từ chối phải do bạn.

Lệnh tương tác của CLI (`/remote-control`, `/leafgit-remote`, `/compact`, `/model`, `/cost`, `/status`, `/clear`, `/memory`, `/review`, `/mcp`, `/help`, `/plan`, `/approvals`, `/diff`) chỉ chạy trong **CLI Terminal** (agent mở sẵn trong terminal), không chạy trong khung chat vì chat gọi agent không có terminal. Gõ chúng trong chat sẽ nhận thông báo chỉ sang CLI Terminal; chọn chúng ở menu `/` cũng vậy. Skill và lệnh tuỳ biến (ví dụ `/critical-peer-reviewer`) vẫn dùng được trong chat.

### 3.10c. Bộ nhớ của agent (`.agents/`): `lgit memory` và tab Memory

`lgit memory [tên] [--json] [-p <project>]` liệt kê các file nhớ (ví dụ `DECISIONS`), dòng thời gian các mục có ngày, skill của bài và số ticket. Tab **Memory** trên Web UI hiển thị cùng nội dung có biểu đồ đếm; bấm một file hoặc skill để mở trong IDE. Nhấn **Refresh** sau khi agent ghi thêm.

### 3.10d. Kiểm thử tự động (ma trận và agent eval)

- `python tests/qa/run_matrix.py --out matrix-report --doc qa/TEST_MATRIX.md` chạy CLI, HTTP/MCP và Playwright trong sandbox (tài khoản giả, không mạng). Job sẽ fail nếu có lệnh, route, công cụ MCP hay handler của trang chưa có ca. Kết quả: [TEST_MATRIX.md](TEST_MATRIX.md).
- `tests/evals/` dùng UiPath `coder_eval` (bản ghim) để chấm agent thật trên một bài mẫu; `coder_eval plan` không tốn token, `run` cần `ANTHROPIC_API_KEY` hoặc `CLAUDE_CODE_OAUTH_TOKEN` (tạo bằng `claude setup-token` với gói Pro/Max). CI chỉ chạy `plan` trừ khi kích hoạt tay.

### 3.11. Bôi đen rồi nhờ AI sửa

1. Tab **IDE**: bôi đen đoạn LaTeX (hoặc chữ trên PDF), bấm **✨ AI Edit Selection**.
2. Khung chat nhỏ hiện cạnh đoạn đã chọn. Gõ yêu cầu hoặc chọn mẫu sẵn.
3. AI trả về diff theo từng từ. **Approve** ghi vào file và biên dịch lại; **Reject** hoặc ✕ giữ nguyên file.
4. Chưa ưng thì gõ tiếp ("ngắn hơn") để nhận đề xuất mới, hoặc hỏi một câu mà không sửa gì.

Chỉ các dòng đã chọn có thể đổi. Claude chạy không có công cụ và không có MCP; Codex chạy với sandbox chỉ đọc, Agy với `--sandbox`. Ô **Auto** áp dụng ngay, không hỏi.

## 4. Hai phương thức (2 Options) sử dụng AI Agent với LeafGit

LeafGit hỗ trợ song song **2 cách làm việc** tùy theo thói quen của bạn — cả hai đều dùng chung bộ **61 công cụ MCP chính thức**, MCP Prompt `/leafgit-remote`, chung kho `.paper_materials/` và đồng bộ lịch sử phiên thời gian thực qua WebSocket:

| Tiêu chí | Option 1: Kết nối MCP trực tiếp qua AI CLI (`ai-agents` / host) | Option 2: Dùng Chatbox MCP ngay trên Web UI (Tab 5) |
|---|---|---|
| **Cách tương tác** | Chat trực tiếp trong session `claude` CLI, `agy` CLI, hoặc `codex` CLI; chạy `lgit ps --json` (hoặc `list_projects`) để chọn dự án rồi truyền `-p <name>`; gõ **`/leafgit-remote`** để đồng bộ real-time sang Tab 5. | Chat trực quan ngay trên khung hội thoại chuẩn Claude Web / Antigravity của LeafGit Tab 5. |
| **Chọn Model** | Theo cấu hình CLI (`--model ...`). | Chọn tức thì từ **Live Model Pool** (cập nhật thời gian thực từ **Claude · Antigravity · Codex** qua nút `↻ Sync Live`). |
| **Đính kèm ảnh / file** | Kéo-thả hoặc gõ `@path` trong CLI. | **Dán ảnh chụp màn hình (`Ctrl+V`)**, kéo-thả PDF/CSV/LaTeX hoặc bấm `+ Attach` / `🖼 Image` -> tự lưu `.paper_materials/chat_attachments/` và chuyển tiếp `@path`. |
| **Remote Web Session** | Gõ `/remote-control` + `/leafgit-remote <url>` trong CLI -> tự stream từng turn sang LeafGit Tab 5 qua Hook/MCP. | Bấm `✦ Claude` / `◈ Agy` / `⬡ Codex` hoặc nút **`⚡ Setup /leafgit-remote & Hooks`** -> tự bắt URL và gắn nút **Open in Claude/Antigravity/Codex Web ↗**. |

### Option 1 — Kết nối MCP trực tiếp & `/leafgit-remote` Real-Time Sync

Chạy `lgit mcp-config` để in cấu hình:

```bash
# 1. Kết nối AI CLI vào LeafGit MCP (stdio, không cần server)
claude mcp add leafgit -- lgit mcp
# Antigravity (agy): thêm vào mcp_config.json
#   {"mcpServers": {"leafgit": {"command": "lgit", "args": ["mcp"]}}}

# 2. Xem danh sách dự án đã đăng ký để chọn đúng `-p <name>`
lgit ps --json

# 3. (Tùy chọn, chạy 1 lần mỗi repo) Cài slash command /leafgit-remote & Claude Code Hooks
lgit remote init-hooks
```

Trong phiên `claude` / `agy` / `codex` đang sống:
1. Gõ `/remote-control` (nếu muốn dùng song song Claude Web / Antigravity Web).
2. Gõ `/leafgit-remote <url_remote_control>` (hoặc `/mcp__leafgit__leafgit-remote` qua MCP Prompt).
3. Mọi lượt hội thoại (`UserPromptSubmit`, `Stop`, `PreCompact`) và link `/remote-control` sẽ tự động stream real-time qua `POST /api/remote-sync/event` -> WebSocket `/ws/events` lên **Tab 5 LeafGit Web UI** mà không cần reload trang.

### Option 2 — Dùng trực tiếp Chatbox MCP trên LeafGit Web UI (Tab 5)

1. Mở **Tab `5. AI Sessions`** -> bấm **`+ New Chat Session`**.
2. Mở **Live Model Pool** trên thanh tiêu đề (bấm **`↻ Sync Live`** để kéo danh sách model mới nhất từ nhà cung cấp) và chọn model phù hợp thuộc **Claude**, **Antigravity**, hoặc **Codex**.
3. Chọn `Skill` bắt buộc (`ieee_conference`, `acm_sigconf`, `thesis_monograph`, `tikz_diagram`), dán ảnh (`Ctrl+V`) hoặc kéo-thả tài liệu thí nghiệm, rồi nhấn **Enter**. Server chạy CLI của bạn ở chế độ không tương tác (`claude -p`, `agy -p`, `codex exec`) trong thư mục paper và đưa câu trả lời vào khung chat. Quyền dùng công cụ theo cấu hình của chính CLI đó; ở chế độ này CLI không hỏi lại được. Lệnh bắt đầu bằng `/` được gửi vào terminal đang mở (nếu có).
4. Nếu muốn chuyển sang giao diện web gốc của nhà cung cấp, bấm **`🔗 Remote`** (hoặc gõ `/remote` trên PTY Drawer) và bấm **Detach** để phiên tiếp tục sống trên nền.

> [!TIP]
> File [AGENT.md](../AGENT.md) trong thư mục gốc đã quy định sẵn quy trình bắt buộc cho cả 2 Option: chạy `lgit ps --json` / `list_projects` để chọn đúng dự án, đọc `skills/` trước khi viết, vẽ mọi hình bằng TikZ độc lập vào `images/` qua `create_and_compile_tikz_figure`, xuất bảng 4 cột qua `apply_reviewer_revision` trước khi sửa phản biện, chạy `check_repo_layout()` trước khi sync, và gọi `log_agent_session` sau mỗi phiên làm việc.

---

## 5. Chuyển từ bản container cũ

1. Sao lưu và đưa các repo bài báo ra thư mục thường (với named volume: `podman volume export leafgit-papers -o papers.tar` rồi giải nén).
2. Trên **host**: bản RPM 1.5–1.7 thì `leafgit down` rồi `sudo dnf remove leafgit`; container chạy tay thì `podman rm -f leafgit` (nó giữ cổng 8765). Volume giữ lại đến khi bạn chắc chắn. Nút **Update** của 1.7.0 không lên được bản này: nó lỗi ở bước tải image và không cài gì.
3. Trong **toolbox**: nếu từng tạo symlink theo hướng dẫn cũ, `sudo rm -f /usr/local/bin/lgit /usr/local/bin/leafgit` (chúng đứng trước `/usr/bin`; RPM tự gỡ những link trỏ vào `/run/host`).
4. Cài bản mới trong toolbox, `lgit register` lại từng repo và đăng nhập lại.

---

## 6. Xử lý sự cố thường gặp (Troubleshooting)

- **Web UI (`http://127.0.0.1:8765`) không phản hồi:** `lgit info`, `lgit logs`, rồi `lgit up`. Cổng bận thì `lgit up --port <khác>`.
- **Overleaf hỏng sát hạn nộp:** vẫn biên dịch và commit bình thường; `lgit sync` vẫn đẩy GitHub trước khi báo lỗi. Chạy `lgit export-zip` (hoặc **Sync → Download zip**) rồi trên Overleaf chọn **New Project → Upload Project**.
- **NotebookLM hỏng:** `lgit nlm ask` và tool `notebooklm_query` tự chuyển sang đọc file `.bib` và `materials/REFERENCES.md` (hoặc `.paper_materials/REFERENCES.md`) trong repo, kèm lý do.
- **`lgit register` từ chối:** thư mục phải nằm trong một Git repo; tên dự án chỉ gồm chữ, số, `.`, `_`, `-`.
- **`lgit ps` báo `missing` hoặc `no git`:** thư mục đã bị xóa/di chuyển, hoặc không còn là Git repo. `lgit project remove <tên>` rồi đăng ký lại.
- **Nút "Sign in with Firefox" bị khóa:** server không có phiên đồ họa. Chạy `lgit down && lgit up` từ terminal trên desktop. GitHub vẫn đăng nhập được bằng `lgit auth github`.
- **Open Project báo thiếu `zenity`:** `sudo dnf reinstall leafgit`, hoặc `lgit register` trong terminal.
- **Tệp không lên Overleaf hoặc bị cảnh báo khi `lgit push` / `lgit sync`:**
  Kiểm tra xem tệp có nằm trong `others/`, `.paper_materials/`, `skills/`, bị `.gitignore` chặn, là tệp `.pdf` chưa được `\includegraphics`, hoặc là tệp văn bản vượt giới hạn **2 MB** của Overleaf hay không. Chạy `lgit repo check` để phát hiện trước khi đồng bộ.
