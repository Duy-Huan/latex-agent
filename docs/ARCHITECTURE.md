# Kiến trúc hệ thống LeafGit

Tài liệu này mô tả LeafGit được ghép từ những gì, dữ liệu nằm ở đâu, và các quy tắc an toàn mà code đang giữ. Cách dùng hằng ngày nằm ở [`USER_GUIDE.md`](USER_GUIDE.md); cây thư mục của một bài báo nằm ở [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md).

## 1. Tổng quan

LeafGit là công cụ viết LaTeX ưu tiên làm việc trên máy mình. Mỗi bài là một Git repo, nối tới GitHub, một project Overleaf (gói Free) và tùy chọn một notebook NotebookLM.

LeafGit là một gói RPM `noarch` cài **trong Fedora Toolbx** (ví dụ `ai-agents`), cạnh các agent CLI. Không cài gì lên host, không có container riêng.

```mermaid
flowchart TB
  subgraph HOST["Máy host Fedora"]
    BRW["Trình duyệt"]
    FF["Firefox (profile riêng của LeafGit)"]
  end
  subgraph TB2["Toolbx ai-agents (dùng chung home, mạng, màn hình với host)"]
    AG["claude / agy / codex CLI"]
    UI["lgit up: Web IDE + API + MCP (127.0.0.1:8765)"]
    CLI["lgit CLI / lgit mcp (stdio)"]
    CORE["Module nghiệp vụ trong leafgit/"]
    BIN["TeX Live, git, gh, git-lfs,<br/>overleaf-cli (đã vá), notebooklm"]
  end
  REPOS[("Repo bài báo")]
  EXT["GitHub · Overleaf · NotebookLM"]

  AG -- "MCP stdio / HTTP" --> CLI
  BRW --> UI
  UI -- "flatpak-spawn --host" --> FF
  UI --> CORE
  CLI --> CORE
  CORE --> REPOS
  CORE --> BIN --> EXT
```

## 2. Các thành phần

### 2.1. Gói cài

| Đường dẫn | Nội dung |
|---|---|
| `/usr/bin/lgit`, `/usr/bin/leafgit` | Symlink tới `/usr/lib/leafgit/lgit.py` |
| `/usr/lib/leafgit/leafgit/` | Mã LeafGit |
| `/usr/lib/leafgit/vendor/` | `notebooklm-py` (không có trong Fedora) |
| `/usr/lib/leafgit/plugins/` | Hai plugin `overleaf`, `notebooklm`, kèm phiên bản trong `plugin.json` |
| `/usr/lib/leafgit/bin/` | Lệnh `overleaf`, `notebooklm`: chạy bản plugin đang dùng |
| `/var/lib/leafgit/plugins/` | Bản plugin cập nhật từ dự án gốc (`leafgit/plugins.py`); bị xóa khi gỡ gói |
| `/usr/share/leafgit/global-skills/` | Skill toàn cục |

Mọi phụ thuộc còn lại là gói Fedora khai trong `nfpm.yaml`, nên `sudo dnf remove leafgit` gỡ luôn những gói đã kéo theo (gói bạn có sẵn từ trước được giữ). Không có lệnh gỡ riêng. `packaging/build_rpm.sh` dựng gói.

### 2.2. Công cụ bên ngoài

`overleaf-cli` ghim ở một commit rồi vá bằng `packaging/patch_overleaf_cli.py`:

| Bản vá | Lý do |
|---|---|
| Đọc đúng ký tự ngoài ASCII | Nếu không, tài liệu có dấu tiếng Việt không sửa được |
| Thêm `tree`, `delete-file` | Cần id để tạo file trong thư mục mới và xóa file trên Overleaf |
| `edit` chỉ gửi các từ đã đổi | Giữ comment và chữ người khác đang gõ |
| `edit --expect-file` | Từ chối ghi nếu tài liệu đã khác bản vừa tải |

Ba giao diện dùng chung các module nghiệp vụ; logic không viết riêng cho giao diện nào:

| Giao diện | Tệp | Ghi chú |
|---|---|---|
| CLI `lgit` | `leafgit/cli.py` | |
| MCP server | `leafgit/mcp_server.py` | stdio, SSE (`/mcp/sse`), Streamable HTTP (`/mcp`, `/mcp/http`). Tool chạy trong thread, khóa theo project. |
| Web IDE + API | `leafgit/web/app.py`, `web/static/index.html` | Giao diện một file, không có bước build; WebSocket `/ws/events`, `/ws/pty`. |

Bố cục vỏ (`index.html`, mọi định danh có tiền tố `layout`): thanh trái `#layoutRail` cố định, `body` chừa chỗ bằng `padding-left`; các tab liên quan gộp thành menu (`data-layout-flyout`), nút `#tabBtn*` giữ nguyên id nên `switchTab` không đổi. Trong tab IDE, `#layoutIdeBar` (nút cây tệp + chuyển chế độ `data-layout-mode` = `latex|both|pdf` trên `#tabIde`) nằm trên `#layoutIdeRow` chứa cây tệp (`#layoutTree`, rộng bằng biến CSS `--layout-tree-w`, kéo bằng `#layoutTreeSplitter`), trình soạn thảo và PDF (rộng theo tỉ lệ phần trăm). Trạng thái lưu ở `localStorage` khóa `leafgit_layout_*` (`rail_hidden`, `tree_hidden`, `tree_w`, `pdf_share`, `mode`), mọi truy cập bọc `try/catch`. Phím tắt: `Ctrl+\` rail, `Ctrl+B` cây tệp.

### 2.3. Các module nghiệp vụ (`leafgit/`)

| Nhóm | Module | Việc làm |
|---|---|---|
| Đồng bộ | `sync_engine.py` | Merge 3 chiều Git ↔ Overleaf, auto-sync |
| | `overleaf_wrapper.py` | Gọi `overleaf-cli`; quy định file nào được đi Overleaf |
| | `git_ops.py` | Thao tác Git; `commit(paths)` chọn file, `remote_state()` đếm commit chưa đẩy/chưa kéo (không dùng mạng), `publish()` đẩy nhánh lên `origin` (không force, không hỏi mật khẩu, che mật khẩu trong lỗi). Front end: `lgit git commit/push`, `/api/git/commit` (`paths`, `push` mặc định false), `/api/git/push`. Công cụ MCP `git_commit_and_push` vẫn như cũ |
| | `chat_changes.py`, `memory_view.py` | Diff và Undo của lượt agent trong chat; tổng quan `.agents/` cho `lgit memory` và tab Memory |
| | `tests/qa/`, `tests/evals/` | Ma trận kiểm thử đo độ bao phủ bằng cách chạy (CLI, HTTP/MCP, Playwright) và agent eval bằng coder_eval; CI: `test-matrix`, `agent-evals` |
| Dự án | `registry.py` | Danh sách project của máy này |
| | `links.py` | Chọn và khóa project Overleaf, notebook |
| | `repo_layout.py` | Tạo và kiểm tra cây thư mục chuẩn |
| Tài khoản | `auth_manager.py` | Đăng nhập GitHub (qua `gh`), Overleaf; trạng thái NotebookLM |
| | `desktop.py` | Đăng nhập bằng Firefox, chọn thư mục project |
| Cài đặt | `server.py`, `updates.py` | Server nền (`up`/`down`), kiểm tra và cài bản mới |
| Viết bài | `compiler.py`, `synctex_mapper.py` | Biên dịch, ánh xạ PDF ↔ nguồn |
| | `scoped_edit.py`, `diff_hunks.py` | Sửa trong phạm vi đã chọn, diff từng đoạn |
| | `agent_runner.py` | Web UI chạy `claude`/`agy`/`codex` một lượt (chat, sửa đoạn bôi đen); khi sửa đoạn chọn, `claude` không có công cụ và file chỉ đổi sau khi tác giả duyệt |
| | `latex_tools.py` | Kiểu LaTeX Workshop: outline, vấn đề từ log biên dịch, đếm từ, khóa `\ref`/`\cite`, SyncTeX xuôi |
| | `bib_manager.py` | BibTeX, tra cứu Scholar |
| | `skills_manager.py` | Quy tắc viết theo repo, hình TikZ |
| | `reviews_manager.py` | Ý kiến reviewer, bảng giải trình |
| | `orchestra.py`, `materials.py` | Quy trình PaperOrchestra, kho nguyên liệu |
| | `notebooklm_bridge.py` | Hỏi đáp có trích dẫn, đồng bộ nguồn |
| | `plugins.py` | Chọn bản plugin đang dùng, cập nhật từ PyPI / GitHub |
| | `sysinfo.py` | Thông tin phiên bản cho `lgit info` và `GET /api/system/info` |
| | `scaffold.py`, `templates/` | Dựng bài mới (`lgit new`, `/api/projects/new`) |
| | `issues.py` | Revision Ticket: file, trạng thái, khóa conflict, xuất rebuttal |
| | `remote.py` | Server từ xa: quét mạng, đường hầm SSH, token, `lgit serve`/`connect` |
| | `relay.py`, `web/hosts.py` | Cổng trung chuyển trên laptop; API `/api/hosts` dùng chung với app |
| | `scm.py`, `github_repo.py`, `web/scm_routes.py` | Cho extension VS Code: file/diff/lịch sử/nhánh theo ref (`/api/scm/*`), repo/issue/PR qua `gh` của người dùng (`/api/github/*`, `gh` đã đăng nhập, không lưu token) |
| | `vsix.py`, `vscode-extension/` | Extension JavaScript thuần; server tự đóng gói `.vsix` bằng zip (`/api/vscode/*`), không cần vsce hay mạng |
| | `tikz.py` | Tìm khối `tikzpicture`/`tikzcd`/pgfplots trong một `.tex`; biên dịch riêng một khối ra PNG để xem trước (route `/api/tikz/blocks`, `/api/tikz/render`; giao diện trong khối `TIKZ AREA` của `index.html`) |
| | `export.py` | Đóng gói zip để tải tay lên Overleaf; đọc tài liệu tham khảo cục bộ khi NotebookLM hỏng |
| Agent | `agent_sessions.py` | Nhật ký phiên làm việc |
| | `remote_bridge.py`, `orca_pool.py`, `model_pool.py` | Kết nối phiên agent bên ngoài, danh sách model |
| Nền | `event_bus.py`, `fsutil.py` | Sự kiện, khóa file, ghi file nguyên tử |

`tikz.py` chạy `pdflatex -no-shell-escape` và `pdftoppm` bằng danh sách đối số (không qua shell), trong thư mục tạm luôn bị xóa, hạn 30 giây, tối đa 2 lần biên dịch song song, mã tối đa 200.000 ký tự. Không có công cụ MCP: bản xem trước chỉ dành cho người dùng Web IDE và không ghi vào repo.

`remote_bridge.py` và `orca_pool.py` chứa các script độc lập dưới dạng chuỗi, được ghi ra nơi khác để chạy.

## 3. Dữ liệu nằm ở đâu

| Nơi | Nội dung |
|---|---|
| `~/.config/leafgit` | `projects.yaml` (project, liên kết Overleaf, khóa), `status/`, `notebooklm/`, `agent_sessions.db`, `events.jsonl`, `sync-*.lock` |
| `~/.config/overleaf-cli` | Phiên đăng nhập Overleaf |
| `~/.local/share/leafgit` | Profile Firefox riêng, `server.json`, `server.log` |
| `~/.config/gh`, `~/.gitconfig` | Của bạn; LeafGit dùng chung |
| Trong repo: `.leafgit/sync_state.json` | Băm SHA-256 của lần đồng bộ trước (không đưa vào Git) |
| Trong repo: nhánh `leafgit/overleaf-remote` | Bản chụp Overleaf, làm gốc để merge |
| Trong repo: `.paper_materials/`, `others/`, `skills/` | Nguyên liệu, dữ liệu, quy tắc viết. Lên GitHub, không lên Overleaf. |

Gói cài không chứa token, cookie hay khóa SSH. dnf không đụng vào các thư mục trong home.

## 4. Các luồng chính

### 4.1. Server và đăng ký repo

1. `lgit up` chạy `lgit ui` thành tiến trình nền (phiên riêng), chỉ nghe `127.0.0.1`, ghi PID và version vào `server.json` (khác version thì `up` khởi động lại; Python chạy với `-P`). Không dùng systemd, không tự bật.
2. `lgit down` chờ mọi khóa `sync-*.lock` rồi mới dừng, để không cắt ngang một lần đẩy.
3. `lgit register` chỉ ghi vào `projects.yaml`: đường dẫn trong toolbox giống host.

### 4.2. Đồng bộ 3 chiều (`lgit sync`)

```mermaid
sequenceDiagram
  participant G as Repo (nhánh của bạn)
  participant S as SyncEngine
  participant O as Overleaf
  S->>G: commit sao lưu
  S->>G: merge GitHub (nếu bật)
  S->>O: tải toàn bộ project (zip)
  S->>G: ghi bản chụp vào leafgit/overleaf-remote
  S->>G: merge bản chụp vào nhánh của bạn
  alt xung đột
    S-->>G: hủy merge, giữ nguyên file của bạn, báo tên file
  else merge sạch
    S->>O: gửi file đã đổi (kèm nội dung "mong đợi")
    alt Overleaf đã bị sửa trong lúc đó
      O-->>S: CHANGED_ON_OVERLEAF
      S->>S: tải lại, merge, thử tiếp (tối đa thêm 2 lần)
    end
    S->>O: tải lại để xác minh
    S->>G: cập nhật gốc merge và trạng thái
  end
```

Một chiều: `lgit pull` (`mirror_pull`) làm worktree giống Overleaf sau khi sao lưu; `lgit push` (`mirror_push`) đọc Overleaf trước và không đụng file đã bị sửa hay xóa ở đó, trừ khi có `--force`. Những việc đã không làm đều được báo lại.

### 4.3. Đăng nhập bằng Firefox

```mermaid
sequenceDiagram
  participant U as LeafGit (toolbox)
  participant F as Firefox host (profile riêng)
  U->>F: flatpak-spawn --host firefox, mở trang đăng nhập
  F-->>U: người dùng đăng nhập; LeafGit đọc cookie của profile (home dùng chung)
  U->>U: kiểm tra ở thư mục tạm rồi mới thay phiên đang lưu
```

GitHub dùng luồng thiết bị của `gh auth login`: LeafGit hiện mã, bạn nhập ở `github.com/login/device`. Không có ô nhập token.

### 4.4. Chọn và khóa liên kết

Danh sách lấy từ chính tài khoản đang đăng nhập. `link` chỉ nhận ID có trong danh sách rồi khóa lại. LeafGit không có chức năng tạo project Overleaf hay notebook. Đổi sang project Overleaf khác sẽ xóa trạng thái đồng bộ và nhánh `leafgit/overleaf-remote`, vì gốc merge cũ mô tả một project khác.

| | Lưu ở | Đi theo Git? |
|---|---|---|
| Liên kết Overleaf + khóa | `projects.yaml` của máy | Không |
| Liên kết NotebookLM + khóa | `.paper_materials/notebooklm_config.json` | Có |

### 4.5. Làm việc từ xa qua SSH

Laptop: `trình duyệt → relay 127.0.0.1:880x → ssh -L → LeafGit trên PC`. Relay chỉ tự trả lời `/api/hosts/…`; mọi HTTP, SSE, WebSocket khác chuyển nguyên sang PC kèm token. Không có đường hầm thì trả 502, không bao giờ làm thay tại chỗ. Relay giữ cùng kiểm tra Host/Origin như `web/app.py` (có test so hai bản).

- `lgit serve on` ghi `<config>/server_token` (0600); có file này thì `lgit up` bắt buộc token. `GET /?token=` đổi lấy cookie HttpOnly, SameSite=Strict, đặt tên theo cổng; token bị che trong log.
- SSH: chỉ khóa (`BatchMode`, `StrictHostKeyChecking=yes`), lệnh chạy qua `toolbox run -c <toolbox> lgit …`; tên, địa chỉ, user, toolbox được kiểm chặt trước khi thành tham số.
- Trạng thái trên laptop: `remotes.yaml`, `remotes/<tên>.*`.
- Terminal web chạy trong tmux (`tmux -L leafgit`); chỉ thao tác Kill mới kết thúc phiên. Token không được đưa vào môi trường terminal.
- Relay theo dõi đường hầm và nối lại (giãn dần tới 60 s) cho tới khi người dùng ngắt.
- Đăng nhập cho server: `/api/hosts/{tên}/login/{overleaf|notebooklm}` do laptop trả lời, không chuyển tiếp. Cookie đi bằng stdin (`lgit serve import-cookies`, `overleaf login --cookie -`), không lưu ở laptop.
- `GET /api/host/folders`: duyệt thư mục trên server (chỉ thư mục).
- Không có MCP tool nào thêm, nối hay xóa server.

## 5. MCP server

57 tool. Cấu hình client bằng `lgit mcp-config`; thêm `?agent=<tên>` để ghi nhật ký đúng agent.

| Nhóm | Tool |
|---|---|
| Dự án và file | `list_projects`, `switch_project`, `read_latex_file`, `write_latex_file`, `grep_project`, `compile_project`, `check_repo_layout`, `init_repo_layout`, `latex_outline`, `latex_problems`, `latex_word_count` |
| Git và Overleaf | `git_status_and_diff`, `git_commit_and_push`, `git_worktrees_status`, `sync_3way`, `sync_pull_overleaf`, `sync_push_overleaf`, `daemon_sync_once`, `check_worktree_parity` |
| Sửa có phạm vi | `get_scoped_edit_task`, `apply_scoped_edit` |
| Tài liệu tham khảo | `list_references`, `normalize_references`, `enrich_bib_metadata`, `verify_citations`, `read_cited_paper` |
| NotebookLM | `notebooklm_status`, `notebooklm_query`, `notebooklm_sync_sources`, `notebooklm_delete_source` |
| Reviewer | `ingest_and_parse_review`, `create_review_scoped_edit`, `apply_reviewer_revision`, `update_review_item`, `export_rebuttal_letter` |
| PaperOrchestra | `orchestra_status`, `orchestra_get_materials`, `orchestra_get_stage_prompt`, `orchestra_save_outline`, `orchestra_register_figure`, `orchestra_record_review` |
| Skills và hình | `list_paper_skills`, `get_paper_skill`, `save_paper_skill`, `create_and_compile_tikz_figure` |
| Phiên agent | `log_agent_session`, `get_session_context`, `get_session_handoff`, `compact_session_context`, `update_session_pins`, `bind_remote_session`, `push_remote_turn`, `poll_pending_prompts` |
| Orca | `orca_pool_status`, `orca_dispatch`, `orca_dispatch_fleet`, `orca_send_followup`, `orca_sync_and_merge` |

Không tool nào tạo, liên kết hay mở khóa project Overleaf và notebook.

### Skill toàn cục (`global-skills/`)

Ngoài skill theo từng repo (`skills/`), gói có 6 skill chung cho agent viết bài. `install-global-skills.sh` cài chúng vào home (`~/.agents/global-skills/`, symlink tới thư mục skill của Claude Code, agy, Orca, Hermes). `critical-peer-reviewer` dựa vào cảnh báo của `compile_project`, gồm cả `Overfull \hbox`.

### Cập nhật

1. Mở Web UI thì LeafGit hỏi `releases/latest` (tối đa một lần mỗi ngày) và hiện chấm báo. Web UI không tự cài.
2. `lgit update` trong terminal: tải RPM của release, kiểm sha256, dừng server, `sudo dnf install`, chạy lại server.
3. Sau đó `lgit update` nâng các gói `texlive*` bằng `sudo dnf upgrade` (`--no-tex` để bỏ qua). TeX Live không bị khóa; lần kiểm tra hằng ngày ghi lại số gói đang chờ để Settings hiển thị.

## 6. Quy tắc an toàn

### 6.1. Dữ liệu bài viết

- Luôn commit sao lưu trước khi đồng bộ; xung đột thì hủy merge.
- Chỉ xóa trên Overleaf những file một lần đồng bộ trước đã merge về máy và nay bị xóa ở máy.
- Tài liệu chỉ được ghi khi còn đúng như bản vừa tải. Ảnh và thao tác xóa được kiểm tra bằng một lần tải ngay trước đó, nên còn khe hở vài giây.
- Một lần ghi chỉ được tin sau khi tải lại và so khớp.
- Không gửi lên Overleaf: file Git bỏ qua (trừ hình PDF được `\includegraphics`), `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`. Nếu Git không đọc được repo thì dừng, không gửi gì.
- File văn bản quá 2 MB bị bỏ qua và báo tên.

### 6.2. Cách ly

- Toolbx **không phải sandbox**. Web IDE, terminal của nó và việc biên dịch LaTeX có cùng quyền với user của bạn trên toàn bộ home, và các agent trong cùng toolbox cũng đọc được phiên đăng nhập LeafGit lưu.
- Cập nhật: sha256 và file cùng đến từ GitHub và RPM chưa ký GPG, nên ai tạo được release thì code của họ chạy bằng root trong toolbox sau khi bạn gõ mật khẩu.

### 6.3. Web và MCP

- Extension VS Code (`vscode-extension/`) chỉ gọi `/api/*` của server, token trong SecretStorage (header `x-leafgit-token`). `/api/scm/*` nhận ref và đường dẫn từ client nên kiểm: ref phải trỏ tới commit và không bắt đầu bằng `-`, đường dẫn nằm trong repo và ngoài `.git`. Route chỉ có đọc, đổi/tạo nhánh và tạo issue/PR; không có hủy thay đổi, xóa, `push --force`, và không có công cụ MCP tương ứng. Tạo issue/PR công khai văn bản nên extension hỏi xác nhận trước.

- `LEAFGIT_AUTH_TOKEN` (nếu đặt) bảo vệ `/api/*`, `/mcp`, `/mcp/*`; WebSocket tự kiểm tra token và `Origin`.
- Yêu cầu thay đổi dữ liệu từ origin khác bị từ chối. Không có token thì tên host lạ bị từ chối (`LEAFGIT_ALLOWED_HOSTS`).
- Khóa liên kết là rào chống làm nhầm, **không phải phân quyền**: tiến trình ghi được file của bạn hoặc gọi được Web API vẫn mở khóa được.

## 7. Biến môi trường

| Biến | Tác dụng |
|---|---|
| `LEAFGIT_CONFIG_DIR` | Thư mục cấu hình (mặc định `~/.config/leafgit`) |
| `LEAFGIT_AUTH_TOKEN` | Bật xác thực cho API và MCP |
| `LEAFGIT_ALLOWED_HOSTS` | Tên host được chấp nhận khi không có token |
| `LEAFGIT_APP_DIR` | Thư mục trạng thái server (mặc định `~/.local/share/leafgit`) |
| `LEAFGIT_DEVICE_NAME` | Tên máy khi làm việc nhiều thiết bị |
| `LEAFGIT_GIT_CREDENTIALS` | Tệp lưu thông tin Git |
| `GH_CONFIG_DIR`, `NOTEBOOKLM_HOME` | Nơi lưu phiên GitHub, NotebookLM |
| `LEAFGIT_URL`, `LEAFGIT_ORCA_URL`, `LEAFGIT_ORCA_TOKEN` | Kết nối bridge agent và Orca |
| `LEAFGIT_SCHOLAR_PROXY`, `SEMANTIC_SCHOLAR_API_KEY` | Tra cứu tài liệu |

## 8. Kiểm thử và phát hành

- `ruff check .`, `ruff format --check .`, `mypy leafgit`, `pytest` (bắt buộc coverage 100% cho `leafgit/`).
- `tests/e2e_playwright.py` chạy Web IDE thật với `pdflatex`.
- Dịch vụ ngoài (`overleaf`, `notebooklm`, `gh`, Firefox, `zenity`, `dnf`) được giả lập trong test.
- CI dựng RPM, cài thật trên image `fedora-toolbox:45`, chạy `lgit up`/`down` rồi `dnf remove`.
- Nhánh: làm việc ở worktree (không push) → `dev` → PR vào `main`.
- Khi `main` nhận một phiên bản chưa có tag `v<version>`, CI tạo tag và GitHub Release kèm RPM. Phiên bản ghi ở `pyproject.toml`, `leafgit/__init__.py` và `leafgit/web/app.py`.

## 9. Giới hạn đã biết

- **Hạ cấp an toàn:** `overleaf-cli` và `notebooklm-py` đi kèm trong cùng một RPM nhưng chỉ được gọi khi cần. Chúng hỏng thì MCP, biên dịch và Git vẫn chạy: `sync` vẫn đẩy GitHub rồi báo lỗi Overleaf, `export-zip` thay cho việc đẩy lên Overleaf, `notebooklm_query` trả lời từ `.bib` và `REFERENCES.md` kèm lý do trong `degraded`.
- Chưa có adapter Git Bridge chính thức của Overleaf Premium.
- TeX Live là gói Fedora của toolbox (Fedora 45: TeX Live 2026), cố ý không khóa; năm TeX Live mới đến cùng Fedora mới.
- **Plugin:** hai công cụ nằm trong cùng một file RPM nhưng tách thư mục và cập nhật riêng (`lgit plugin`). Người dùng được hỏi **trước**; đồng ý rồi mới tải, chạy thử (không stdin, phiên riêng, không dùng được terminal hay vé sudo) và cài. Bản `overleaf` đã cập nhật chỉ được dùng khi khớp bản vá và bản ghim của LeafGit đang cài; nâng LeafGit thì quay về bản đi kèm. Mã bên thứ ba này không được LeafGit rà soát mà dùng phiên đăng nhập của bạn.

- Đăng nhập bằng Firefox, chọn thư mục bằng `zenity` và `lgit update` mới được kiểm bằng test giả lập cho tới khi thử trên máy thật.
- Gói dựng cho Fedora 45. Nâng toolbox lên Fedora mới thì cần kiểm tra lại phụ thuộc.
- Server không tự bật sau khi khởi động lại máy.
- Sự kiện thời gian thực chỉ phát trong cùng tiến trình: thao tác từ CLI hay MCP stdio được ghi vào `events.jsonl` nhưng không đẩy lên Web UI đang mở.

## 10. Công cụ soạn thảo kiểu LaTeX Workshop

`latex_tools.py` chỉ đọc (không ghi file nào, không gọi mạng). Ba bề mặt dùng chung:

- Web: `GET /api/latex/outline|problems|wordcount|completions`, `POST /api/latex/synctex-forward`. CLI: `lgit latex outline|problems|wordcount`. MCP chỉ có ba tool đọc `latex_outline`, `latex_problems`, `latex_word_count`.
- **Outline**: theo `\input`/`\include`/`\subfile` từ file chính (tối đa 200 file, không ra ngoài repo, bỏ thư mục `IGNORED_DIRS`), lấy `\section`…`\paragraph`, hình, bảng (kèm `\caption`) và `\label`, kèm file:dòng. Đọc file đã lưu, không đọc bản chưa lưu trong editor.
- **Problems**: `parse_problems` đọc `.log` của lần biên dịch cuối, theo dõi ngăn xếp `(file` để gán file cho cảnh báo (heuristic, vì log ngắt dòng ở 79 ký tự), gom lỗi `file:line:` và `!`, cảnh báo (kể cả dòng nối `(pkg)`) và hộp tràn/thiếu. Bản cũ `compiler.parse_latex_log` vẫn dùng cho kết quả `/api/compile`.
- **SyncTeX xuôi** chạy `synctex view`; thiếu `synctex`, thiếu PDF hay không có vị trí thì trả `available: false` kèm lý do, giao diện chỉ hiện thông báo. SyncTeX ngược là nháy đúp PDF (`/api/ide/resolve-selection`, có sẵn).
- **Gợi ý**: lệnh, môi trường và khóa `\ref`/`\cite` ở phía trình duyệt (`lwCompletionContext`, `lwCompleteOptions`); khóa lấy từ `/api/latex/completions`. Phần gắn vào CodeMirror cần `@codemirror/autocomplete` từ CDN; offline thì editor vẫn chạy, chỉ không có gợi ý.
- **Tự biên dịch khi sửa** mặc định tắt, nhớ trong `localStorage` của trình duyệt; bật thì 2 giây sau lần sửa cuối gọi lại luồng lưu + biên dịch như `Ctrl+S`.
- **Đếm từ** tự cài (`method: builtin`): bỏ phần trước `\begin{document}`, chú thích, toán, môi trường toán/verbatim, tham số của `\cite`/`\ref`/`\label`…; đây là số gần đúng, không phải `texcount`.
