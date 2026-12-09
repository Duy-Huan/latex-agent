# Tiêu chuẩn QA của LeafGit

## 1. Hai mức kiểm, ghi riêng

| Mức | Là gì | Tính là đạt? |
|---|---|---|
| Trước release | Test tự động và chạy thử từ mã nguồn (venv, sandbox cách ly, CI). Không có tài khoản thật | Không. Chỉ để bắt lỗi sớm |
| Bản cài | Gói RPM tải từ GitHub Release, cài trong toolbox `ai-agents`, `lgit update` trên máy tác giả | Có. Chỉ mức này mới tính |

Trạng thái ghi trong các bảng: `ĐẠT`, `LỖI` (kèm mã Q), `CHỜ` (cần người dùng), `-` chưa chạy.

## 2. Các lớp kiểm và cách chạy

| Lớp | Lệnh | Đo cái gì | Cổng |
|---|---|---|---|
| Lint, kiểu | `ruff check .`, `ruff format --check .`, `mypy leafgit` | Phong cách, kiểu | Sạch |
| Test đơn vị và tích hợp | `pytest` (dùng `--no-cov` khi chỉ chạy một phần) | Dòng và nhánh của `leafgit/` (`branch = true`) | 100% dòng và 100% nhánh |
| E2E Web IDE | `python tests/e2e_playwright.py --screenshots-dir <dir>` (cần `pdflatex`, `playwright install chromium`) | Luồng chính trên trình duyệt thật | Mọi bước PASS |
| Ma trận | `python tests/qa/run_matrix.py --out matrix-report --doc qa/TEST_MATRIX.md` | Mỗi lệnh `lgit`, route HTTP/WS, công cụ MCP, handler `on*`/listener của trang có ít nhất một ca chạm tới (đo bằng cách chạy) | 0 ca lỗi, 0 mục thiếu. Thiếu mục là job fail |
| Agent eval | `coder-eval plan tests/evals/tasks/*.yaml` (không tốn token); `coder-eval run ...` cần `claude` đã đăng nhập hoặc `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN` | Agent thật dùng `/ask`, chat agent, MCP, skill đúng giới hạn | CI chỉ chạy `plan`. Chạy thật là kiểm tay trên bản cài |
| Kiểm tay trên bản cài | Làm theo [FLOWS.md](FLOWS.md), ghi vào [RUNS.md](RUNS.md) | Tài khoản thật, Firefox host, `sudo dnf`, laptop qua SSH | Mọi ca `ĐẠT` trên cùng một bản |

CI (`.github/workflows/ci-cd.yml`) chạy: lint + mypy, pytest, E2E, ma trận, build RPM, cài/chạy/gỡ RPM trong `fedora-toolbox:45`, plan của agent eval. Ma trận và các job kiểm cần `latexdiff` trong CI.

### Ma trận (`tests/qa/`)

- `sandbox.py`: thư mục cách ly, tài khoản giả, không có mạng; `git()` tự đặt `GIT_*_NAME/EMAIL`.
- `cli_cases.py`, `api_cases.py`, `ui_cases.py` + `ui_flows.py` + `ui_kit.py`: ca CLI, ca HTTP/WS/MCP, ca Playwright. `qa_server.py` chạy server thử.
- Độ bao phủ đo bằng cách chạy: header `x-qa-route` cho route, gián điệp trên công cụ MCP, bộ ghi sự kiện trình duyệt đối chiếu với `on*` và listener trong `index.html`.
- Thêm lệnh, route, tool MCP hoặc handler mới thì ma trận sẽ báo thiếu ca: thêm ca vào đúng file rồi chạy lại.

## 3. Cổng trước khi phát hành

Một bản chỉ được đề nghị phát hành khi cả sáu mục đều đúng:

1. `ruff`, `mypy` sạch; `pytest` 100% dòng và nhánh.
2. Ma trận: 0 lỗi, 0 thiếu; E2E PASS.
3. CI trên `dev` xanh mọi job (gồm cài RPM trong toolbox).
4. Version đồng bộ ở `pyproject.toml`, `leafgit/__init__.py`, `FastAPI(...)` trong `leafgit/web/app.py`.
5. `qa/TEST_MATRIX.md` đã sinh lại và commit; tài liệu liên quan (`docs/`, `CLAUDE.md`) khớp với thay đổi.
6. Sau khi phát hành: `lgit update` rồi chạy lại cột "Bản cài" ([FLOWS.md](FLOWS.md)) và eval trên bản cài (`LEAFGIT_LIB=/usr/lib/leafgit LEAFGIT_PYTHON=/usr/bin/python3 LEAFGIT_REPO=<repo>`), ghi vào [RUNS.md](RUNS.md).

Quy trình nhánh: worktree không bao giờ push lên GitHub; gộp vào `dev` rồi push `dev`; `main` chỉ nhận PR `dev` → `main` khi CI xanh và người dùng yêu cầu phát hành. Agent nhánh `main` review và phát hành; không tự gộp vào `main`.

## 4. "100%" nghĩa là gì (và không có nghĩa là gì)

| Lớp | Đo bằng | Ý nghĩa |
|---|---|---|
| Dòng và nhánh của `leafgit/` | `pytest` (cổng 100%) | Mỗi dòng và mỗi nhánh được chạy ít nhất một lần |
| Lệnh, route, tool MCP, handler trang | `run_matrix.py` | Mỗi mục có ít nhất một ca, gồm ca thành công và ca bị từ chối |
| Dịch vụ ngoài (Firefox host, `zenity`, `sudo dnf`, `ssh`, `gh`, `overleaf`, `notebooklm`) | Bản giả trong test và sandbox | Chạy với bản giả, không chạy thật |
| Tài khoản thật | Kiểm tay có chỉ định (xem RUNS.md) | Chỉ trên project/notebook thử |
| Nối hai máy qua SSH | Chưa kiểm | Cần laptop thật |

Không phép đo nào chứng minh "không sót tổ hợp thao tác nào" hay "không còn bug". Báo cáo phải nói rõ đã kiểm gì, lỗi gì, chưa kiểm gì; không hứa "100% không lỗi".

## 5. Quy tắc an toàn khi kiểm trên tài khoản thật

- Chỉ ghi vào project Overleaf `test`, notebook thử do người dùng chọn và repo `leafgit-test*`. Tài khoản chứa việc thật bên cạnh.
- Ca "phải bị từ chối" dùng ID bịa và phải nối sau một điều kiện đã kiểm. Ca từ chối mà không bị từ chối sẽ làm thật (đã từng liên kết nhầm một bài thử vào project thật; hoàn tác kịp).
- Kiểm bản cài trên bản thật trong toolbox `ai-agents`, không dựng container phụ hay container tạm. Kiểm trong môi trường sạch thì dùng CI. Sau khi build cục bộ phải dọn.
- Không ghi token, cookie, mật khẩu vào log hay tài liệu.
- Không đẩy ép (`--force`), không xóa hay ghi đè thứ chưa xem.

## 6. Bẫy đã gặp khi viết và chạy kiểm

- Bộ ghi toast loại bỏ toast trùng liên tiếp: mỗi ca bắt đầu bằng dấu `''`, `home()` đặt lại `toast_mark=0`.
- xterm tải muộn: chờ `window.XtermTerminal`. Drawer mở sẵn. Timeline chat vẽ lại khi thăm dò: chèn phần tử và bấm trong cùng một `evaluate`.
- Route handler đồng bộ của Playwright phải là hàm thật hoặc `lambda`.
- Job nền (open project) chạy đua: dùng `_settled(api)` rồi mong 202 rồi lỗi.
- Khóa `index.lock` khi vừa làm mới trạng thái: `git --no-optional-locks` trong `run_raw`.
- CI không có danh tính git: sandbox đặt biến môi trường; CI cần `latexdiff`.
- Nhánh phụ thuộc máy (vd. có `agy` cài sẵn hay không) làm thủng độ phủ trên CI: kiểm bằng test dựng sẵn, không phụ thuộc môi trường.
- Mã trong chuỗi nhúng (`remote_bridge.py`, `orca_pool.py`) không import được; không đếm như hàm module.
- Script sửa tệp bằng `assert` sẽ dừng nếu `ruff format` đã đổi chuỗi: đọc lại trước khi thay.
- Chạy eval trên bản cài có thể chạm giới hạn 5 giờ của gói Pro: đó không phải lỗi sản phẩm; chờ rồi chạy lại phần còn lại.
- Eval: tên lệnh là `coder-eval` (gạch ngang); cần `TELEMETRY_ENABLED=false`; tùy chọn thư mục là `--run-dir`.

## 7. Quy trình khi tìm thấy lỗi

1. Ghi vào [BUGS.md](BUGS.md): mã Q kế tiếp, ca (mã trong FLOWS), mức (A mất dữ liệu hoặc lỗ hổng, B tính năng hỏng, C khó hiểu hoặc hiển thị).
2. Sửa kèm test chặn tái phát (giữ cổng 100%) và ca trong ma trận nếu là bề mặt mới.
3. Đẩy `dev`, chờ CI xanh, đề nghị phát hành.
4. Sau `lgit update`, chạy lại ca đó và **toàn bộ** cột "Bản cài" trên cùng bản.
5. Hoàn thành khi mọi ca `ĐẠT` trên cùng một bản phát hành và không còn lỗi mở.
