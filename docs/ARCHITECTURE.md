# Kiến trúc hệ thống LeafGit

Tài liệu này mô tả LeafGit được ghép từ những gì, dữ liệu nằm ở đâu, và các quy tắc an toàn mà code đang giữ. Cách dùng hằng ngày nằm ở [`USER_GUIDE.md`](USER_GUIDE.md); cây thư mục của một bài báo nằm ở [`PROJECT_LAYOUT.md`](PROJECT_LAYOUT.md).

## 1. Tổng quan

LeafGit là công cụ viết LaTeX ưu tiên làm việc trên máy mình. Mỗi bài là một Git repo, nối tới GitHub, một project Overleaf (gói Free) và tùy chọn một notebook NotebookLM.

Mô hình triển khai gồm 3 lớp:

```mermaid
flowchart TB
  subgraph HOST["Lớp 1: máy host Fedora"]
    W["/usr/bin/leafgit (lgit)<br/>wrapper, chỉ dùng stdlib"]
    BR["systemd --user<br/>leafgit-bridge.path / .service"]
    Q["Quadlet leafgit.container<br/>+ mounts.conf sinh tự động"]
    FF["Firefox (profile riêng)"]
    REPOS[("Repo bài báo<br/>dưới $HOME hoặc /mnt")]
  end
  subgraph TB2["Lớp 2: Toolbx ai-agents"]
    AG["claude / agy / codex CLI"]
  end
  subgraph CT["Lớp 3: container leafgit (rootless Podman)"]
    UI["Web IDE + API (FastAPI)"]
    MCP["MCP server (FastMCP)"]
    CLI["lgit CLI"]
    CORE["Module nghiệp vụ trong leafgit/"]
    BIN["TeX Live, git, gh, git-lfs,<br/>overleaf-cli (đã vá), notebooklm"]
  end
  EXT["GitHub · Overleaf · NotebookLM"]

  AG -- "MCP http://127.0.0.1:8090/mcp" --> MCP
  AG -- "lgit (flatpak-spawn --host)" --> W
  W -- "podman exec" --> CLI
  W --> Q
  Q --> CT
  REPOS -- "mount 1:1" --> CT
  UI -- "ghi yêu cầu vào bridge/" --> BR
  BR --> W
  W --> FF
  UI --> CORE
  MCP --> CORE
  CLI --> CORE
  CORE --> BIN --> EXT
```

Container chỉ mở cổng trên `127.0.0.1`: `8080` (Web UI) và `8090` (MCP), cả hai trỏ vào cùng một tiến trình trong container (cổng 8765). Không có Podman lồng trong container, và image không nằm trong RPM.

## 2. Các thành phần

### 2.1. Trên máy host

| Thành phần | Tệp nguồn | Vai trò |
|---|---|---|
| Wrapper `leafgit` / `lgit` | `packaging/leafgit_host.py` | Quản lý container, đăng ký mount, mở Firefox, chuyển các lệnh còn lại vào container. Chỉ dùng thư viện chuẩn. |
| Quadlet | `packaging/leafgit.container` | Định nghĩa container. Không mount `$HOME` hay `/mnt`. |
| Drop-in mount | `~/.config/containers/systemd/leafgit.container.d/mounts.conf` | Sinh tự động, mỗi repo một dòng `Volume=<đường dẫn>:<đường dẫn>:z`. |
| Bridge | `packaging/leafgit-bridge.path`, `.service` | Theo dõi yêu cầu do container ghi ra và gọi wrapper. |
| RPM `noarch` | `nfpm.yaml` | `/usr/bin/leafgit`, symlink `/usr/bin/lgit`, Quadlet (ghim image đúng version của gói), unit systemd (bridge, kiểm tra cập nhật), helper cập nhật + polkit, skill toàn cục. Phụ thuộc `podman`, `python3`, `polkit`. |

Trong Toolbx (có `/run/.toolboxenv`), wrapper tự chạy lại chính nó trên host bằng `flatpak-spawn --host`.

### 2.2. Trong container

Image build từ `Containerfile` (Fedora), gồm TeX Live, Git, `gh`, `git-lfs`, `openssh-clients`, `notebooklm`, và `overleaf-cli` ghim ở một commit rồi vá bằng `container/patch_overleaf_cli.py`:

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

### 2.3. Các module nghiệp vụ (`leafgit/`)

| Nhóm | Module | Việc làm |
|---|---|---|
| Đồng bộ | `sync_engine.py` | Merge 3 chiều Git ↔ Overleaf, auto-sync |
| | `overleaf_wrapper.py` | Gọi `overleaf-cli`; quy định file nào được đi Overleaf |
| | `git_ops.py` | Thao tác Git |
| Dự án | `registry.py` | Danh sách project của máy này |
| | `links.py` | Chọn và khóa project Overleaf, notebook |
| | `repo_layout.py` | Tạo và kiểm tra cây thư mục chuẩn |
| Tài khoản | `auth_manager.py` | Đăng nhập GitHub (qua `gh`), Overleaf; trạng thái NotebookLM |
| | `host_bridge.py` | Phía container của bridge |
| Viết bài | `compiler.py`, `synctex_mapper.py` | Biên dịch, ánh xạ PDF ↔ nguồn |
| | `scoped_edit.py`, `diff_hunks.py` | Sửa trong phạm vi đã chọn, diff từng đoạn |
| | `bib_manager.py` | BibTeX, tra cứu Scholar |
| | `skills_manager.py` | Quy tắc viết theo repo, hình TikZ |
| | `reviews_manager.py` | Ý kiến reviewer, bảng giải trình |
| | `orchestra.py`, `materials.py` | Quy trình PaperOrchestra, kho nguyên liệu |
| | `notebooklm_bridge.py` | Hỏi đáp có trích dẫn, đồng bộ nguồn |
| Agent | `agent_sessions.py` | Nhật ký phiên làm việc |
| | `remote_bridge.py`, `orca_pool.py`, `model_pool.py` | Kết nối phiên agent bên ngoài, danh sách model |
| Nền | `event_bus.py`, `fsutil.py` | Sự kiện, khóa file, ghi file nguyên tử |

`remote_bridge.py` và `orca_pool.py` chứa các script độc lập dưới dạng chuỗi, được ghi ra nơi khác để chạy.

## 3. Dữ liệu nằm ở đâu

| Nơi | Nội dung |
|---|---|
| `~/.config/leafgit` trên host (`/config` trong container) | `projects.yaml` (project, liên kết Overleaf, khóa), `bridge/`, `gh/`, `notebooklm/`, `git-credentials`, `gitconfig`, `agent_sessions.db`, `events.jsonl`, `sync-*.lock` |
| `~/.config/overleaf-cli` | Phiên đăng nhập Overleaf |
| `~/.local/share/leafgit/firefox` | Profile Firefox riêng để đăng nhập. Container không thấy. |
| Trong repo: `.leafgit/sync_state.json` | Băm SHA-256 của lần đồng bộ trước (không đưa vào Git) |
| Trong repo: nhánh `leafgit/overleaf-remote` | Bản chụp Overleaf, làm gốc để merge |
| Trong repo: `.paper_materials/`, `others/`, `skills/` | Nguyên liệu, dữ liệu, quy tắc viết. Lên GitHub, không lên Overleaf. |

Image không chứa token, cookie hay khóa SSH.

## 4. Các luồng chính

### 4.1. Khởi động và đăng ký repo

1. `leafgit up` kiểm tra lại mọi đường dẫn đã đăng ký, sinh `mounts.conf`, `daemon-reload`, khởi động container.
2. `lgit register` thêm đường dẫn vào `~/.local/share/leafgit/mounts.json` (container không thấy), sinh lại mount và **khởi động lại container**. Trước khi dừng, wrapper chờ các khóa `sync-*.lock` để không cắt ngang một lần đẩy.
3. Git worktree được mount kèm thư mục `.git` của repo gốc.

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
  participant U as Web UI (trong container)
  participant B as bridge/requests
  participant H as Wrapper (host)
  participant F as Firefox (profile riêng)
  U->>B: ghi yêu cầu {kind: login, provider}
  B->>H: systemd .path kích hoạt
  H->>F: mở trang đăng nhập
  F-->>H: người dùng đăng nhập, wrapper đọc cookie
  H->>U: lgit auth import-browser (cookie qua stdin)
  U->>U: kiểm tra ở thư mục tạm rồi mới thay phiên đang lưu
```

GitHub dùng luồng thiết bị của `gh auth login`: LeafGit hiện mã, bạn nhập ở `github.com/login/device`. Không có ô nhập token.

### 4.4. Chọn và khóa liên kết

Danh sách lấy từ chính tài khoản đang đăng nhập. `link` chỉ nhận ID có trong danh sách rồi khóa lại. LeafGit không có chức năng tạo project Overleaf hay notebook. Đổi sang project Overleaf khác sẽ xóa trạng thái đồng bộ và nhánh `leafgit/overleaf-remote`, vì gốc merge cũ mô tả một project khác.

| | Lưu ở | Đi theo Git? |
|---|---|---|
| Liên kết Overleaf + khóa | `projects.yaml` của máy | Không |
| Liên kết NotebookLM + khóa | `.paper_materials/notebooklm_config.json` | Có |

## 5. MCP server

55 tool. Cấu hình client bằng `leafgit mcp-config`; thêm `?agent=<tên>` để ghi nhật ký đúng agent.

| Nhóm | Tool |
|---|---|
| Dự án và file | `list_projects`, `switch_project`, `read_latex_file`, `write_latex_file`, `grep_project`, `compile_project`, `check_repo_layout`, `init_repo_layout` |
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

Ngoài skill theo từng repo (`skills/`), mã nguồn có 6 skill chung cho agent viết bài. Chúng không chạy trong container: `install-global-skills.sh` cài vào máy chạy agent (`~/.agents/global-skills/`, symlink tới thư mục skill của Claude Code, agy, Orca, Hermes). `critical-peer-reviewer` dựa vào cảnh báo của `compile_project`, gồm cả `Overfull \hbox`.

### Cập nhật (chỉ bản cài RPM)

1. `leafgit-update-check.timer` hỏi `releases/latest` mỗi ngày và ghi kết quả cho Web UI. Không tự cài.
2. **Settings → Updates → Update** (hoặc `leafgit update`): tải image `:<version mới>` trong khi bản cũ vẫn chạy.
3. `pkexec /usr/libexec/leafgit/leafgit-update-root`: host hỏi mật khẩu; helper tự tải RPM và chạy `dnf install`.
4. Wrapper bản mới chờ khóa sync, khởi động lại container, cập nhật skill nếu bạn đã cài. Không lên được thì báo lệnh `dnf downgrade`.

## 6. Quy tắc an toàn

### 6.1. Dữ liệu bài viết

- Luôn commit sao lưu trước khi đồng bộ; xung đột thì hủy merge.
- Chỉ xóa trên Overleaf những file một lần đồng bộ trước đã merge về máy và nay bị xóa ở máy.
- Tài liệu chỉ được ghi khi còn đúng như bản vừa tải. Ảnh và thao tác xóa được kiểm tra bằng một lần tải ngay trước đó, nên còn khe hở vài giây.
- Một lần ghi chỉ được tin sau khi tải lại và so khớp.
- Không gửi lên Overleaf: file Git bỏ qua (trừ hình PDF được `\includegraphics`), `others/`, `.paper_materials/`, `skills/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`. Nếu Git không đọc được repo thì dừng, không gửi gì.
- File văn bản quá 2 MB bị bỏ qua và báo tên.

### 6.2. Ranh giới host ↔ container

Container ghi được `~/.config/leafgit`, nên host **không tin** bất cứ thứ gì đọc từ đó:

- Mỗi đường dẫn được kiểm tra lại mỗi lần sinh mount: phải là Git repo dưới `$HOME` hoặc `/mnt`, không nằm trong thư mục ẩn, không chứa khoảng trắng hay ký tự đặc biệt, và trên hệ tệp gán nhãn SELinux được.
- Danh sách repo được mount nằm ở `~/.local/share/leafgit/mounts.json`, ngoài tầm ghi của container. Đường dẫn đã đăng ký mà nay trỏ sang nơi khác (bị thay bằng symlink) thì bị bỏ qua.
- File `.git` của worktree chỉ được chấp nhận khi repo gốc cũng trỏ ngược về đúng worktree đó.
- Đường dẫn do container (hoặc Web UI) đưa ra chỉ được mount sau khi bạn đồng ý trong hộp thoại `zenity` trên host. Không hiện được hộp thoại thì từ chối.
- Cập nhật: container chỉ gửi được "kiểm tra" hoặc "cập nhật", không chọn được version, địa chỉ hay file.
- Helper chạy bằng root không nhận tham số, chỉ lấy release mới nhất của `Duy-Huan/leafgit`, tải vào thư mục của root, kiểm sha256, tên gói, kiến trúc và chỉ cài bản **mới hơn**. Giới hạn: checksum và file cùng đến từ GitHub, nên ai tạo được release thì code của họ chạy bằng root sau khi bạn gõ mật khẩu (RPM chưa ký GPG).
- Đọc file yêu cầu với `O_NOFOLLOW`, ghi bằng file tạm rồi `os.replace`.
- Yêu cầu từ container chỉ gọi được hai việc cố định (đăng nhập, mở project) qua `systemd-run`.

### 6.3. Web và MCP

- `LEAFGIT_AUTH_TOKEN` (nếu đặt) bảo vệ `/api/*`, `/mcp`, `/mcp/*`; WebSocket tự kiểm tra token và `Origin`.
- Yêu cầu thay đổi dữ liệu từ origin khác bị từ chối. Không có token thì tên host lạ bị từ chối (`LEAFGIT_ALLOWED_HOSTS`).
- Khóa liên kết là rào chống làm nhầm, **không phải phân quyền**: tiến trình ghi được file của bạn hoặc gọi được Web API vẫn mở khóa được.

## 7. Biến môi trường

| Biến | Tác dụng |
|---|---|
| `LEAFGIT_CONFIG_DIR` | Thư mục cấu hình (mặc định `~/.config/leafgit`) |
| `LEAFGIT_AUTH_TOKEN` | Bật xác thực cho API và MCP |
| `LEAFGIT_ALLOWED_HOSTS` | Tên host được chấp nhận khi không có token |
| `LEAFGIT_DEVICE_NAME` | Tên máy khi làm việc nhiều thiết bị |
| `LEAFGIT_GIT_CREDENTIALS` | Tệp lưu thông tin Git |
| `GH_CONFIG_DIR`, `NOTEBOOKLM_HOME` | Nơi lưu phiên GitHub, NotebookLM |
| `LEAFGIT_URL`, `LEAFGIT_ORCA_URL`, `LEAFGIT_ORCA_TOKEN` | Kết nối bridge agent và Orca |
| `LEAFGIT_SCHOLAR_PROXY`, `SEMANTIC_SCHOLAR_API_KEY` | Tra cứu tài liệu |

## 8. Kiểm thử và phát hành

- `ruff check .`, `ruff format --check .`, `mypy leafgit packaging/*.py`, `pytest` (bắt buộc coverage 100% cho `leafgit/` và `packaging/`).
- `tests/e2e_playwright.py` chạy Web IDE thật với `pdflatex`.
- Dịch vụ ngoài (`overleaf`, `notebooklm`, `gh`, `podman`, `systemctl`, Firefox) được giả lập trong test.
- Nhánh: làm việc ở worktree (không push) → `dev` → PR vào `main`.
- Khi `main` nhận một phiên bản chưa có tag `v<version>`, CI đẩy image `ghcr.io/duy-huan/leafgit:<version>` và `:latest`, tạo tag và GitHub Release kèm RPM. Phiên bản ghi ở `pyproject.toml`, `leafgit/__init__.py` và `leafgit/web/app.py`.

## 9. Giới hạn đã biết

- Cài đặt bằng RPM, chạy qua Quadlet, đăng nhập bằng Firefox và **cập nhật tự động** mới được kiểm bằng test giả lập, **chưa thử đầu-cuối trên máy thật**.
- `lgit unregister` bỏ mount nhưng project vẫn còn trong danh sách (`lgit ps` hiện `missing`); xóa hẳn bằng `lgit project remove <tên>`.
- `lgit remote init-hooks` mặc định trỏ cổng 8765; với bản RPM truyền `--url http://127.0.0.1:8080`.
- Sự kiện thời gian thực chỉ phát trong cùng tiến trình: thao tác từ CLI hay MCP stdio được ghi vào `events.jsonl` nhưng không đẩy lên Web UI đang mở.
- Bản RPM trước 1.7.0 không tự cập nhật được; cài 1.7.0 bằng tay một lần.
