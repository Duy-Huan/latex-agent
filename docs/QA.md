# QA-QC LeafGit

## Quy ước

- Hai mức kiểm, ghi riêng:
  - **Trước release:** test tự động và chạy thử từ mã nguồn trong thư mục cách ly (không có tài khoản thật). Chỉ để bắt lỗi sớm.
  - **Bản cài:** gói tải từ GitHub Release, cài trong toolbox `ai-agents`, tài khoản thật. Chỉ mức này mới tính là đạt.
- Trạng thái: `ĐẠT`, `LỖI` (kèm mã), `CHỜ` (cần người dùng), `-` chưa chạy.
- Chỉ ghi vào project Overleaf `test`, notebook thử do người dùng chọn và repo `leafgit-test*`. Ca "phải bị từ chối" dùng ID bịa.
- Không ghi token, cookie hay mật khẩu vào file này.
- Vòng lặp: ghi lỗi → sửa kèm test → `dev` → agent nhánh main review và release → `lgit update` → chạy lại **toàn bộ** cột "Bản cài".
- Hoàn thành khi mọi ca đều `ĐẠT` trên cùng một bản release và không còn lỗi mở.

## 1. Luồng sử dụng hoàn chỉnh

Mỗi luồng đi từ đầu đến cuối như người dùng thật.

| Mã | Luồng | Các bước | Trước release (1.9.0) | Bản cài |
|---|---|---|---|---|
| F01 | Máy mới | Tải RPM, đối chiếu sha256, `sudo dnf install`, `lgit up`, nối agent, mở Web UI | - | CHỜ |
| F02 | Bài mới | `git init`, `lgit repo init`, `lgit register`, viết, biên dịch, `repo check`, commit | ĐẠT | - |
| F03 | Bài có sẵn | `lgit bootstrap` hoặc Open Project, bố cục chỉ thêm file thiếu | ĐẠT (CLI), - (zenity) | - |
| F04 | Liên kết | Đăng nhập, `lgit link overleaf`, `lgit link notebooklm`, khóa | CHỜ | CHỜ |
| F05 | Viết hằng ngày | Sửa trên Web IDE, tìm/thay, biên dịch, diff trực tiếp, hoàn tác, commit | ĐẠT | - |
| F06 | Viết cùng agent | Claude CLI đọc, sửa, biên dịch, kiểm tra qua MCP | - | - |
| F07 | Đồng bộ | `lgit sync` hai chiều với Overleaf và GitHub | CHỜ | CHỜ |
| F08 | Phản biện | Nạp nhận xét, bảng ý kiến, sửa theo vùng chọn, xuất thư giải trình | ĐẠT | - |
| F09 | Nộp bài khi Overleaf hỏng | Biên dịch, commit, `lgit export-zip`, tải zip lên Overleaf | ĐẠT (trừ bước tải lên) | - |
| F10 | NotebookLM hỏng | `lgit nlm ask` trả lời từ `.bib` và `REFERENCES.md`, ghi rõ lý do | ĐẠT | - |
| F11 | Máy thứ hai | `bootstrap`, hydrate phiên agent, vai trò node | - | - |
| F12 | Cập nhật | Settings báo bản mới, `lgit update`, server khởi động lại, dữ liệu còn | - | - |
| F13 | Gỡ và cài lại | Làm đúng mục Uninstall trong README rồi cài lại | - | CHỜ |

## 2. Nhánh theo nhóm chức năng

Cột "Nhánh phải kiểm" gồm cả đường lỗi.

| Mã | Nhóm | Lệnh / thao tác | Nhánh phải kiểm | Trước release | Bản cài |
|---|---|---|---|---|---|
| I02 | Cài đặt | `lgit --help`, `info`, công cụ đi kèm | Không có cảnh báo lạ | ĐẠT | - |
| S01 | Server | `up`, `down`, `info`, `logs`, `ui` | Chạy lặp, đổi version, cổng bận, cổng sai, đang sync thì không dừng; chỉ nghe 127.0.0.1 | ĐẠT | - |
| S02 | Server | Đóng terminal đã chạy `up` | Server vẫn sống | - | - |
| P01 | Project | `register`, `unregister`, `ps`, `project add/list/use/remove`, `status`, `config` | Không phải Git repo, tên sai, thư mục không tồn tại, project không có | ĐẠT | - |
| P02 | Project | Open Project | zenity, đường dẫn tuyệt đối, hủy chọn, đường dẫn sai | ĐẠT (trừ zenity) | - |
| A01 | GitHub | `auth status`, `auth github` | Đã đăng nhập, chưa đăng nhập, hủy; ngắt kết nối | - | - |
| A02 | Overleaf | Firefox, `auth overleaf`, `login` | Cookie đúng, cookie sai (không ghi đè cookie cũ), hết hạn | ĐẠT (cookie sai) | CHỜ |
| A03 | NotebookLM | Firefox, `auth notebooklm` | Đăng nhập, hủy, hết hạn | - | CHỜ |
| L01 | Liên kết | `link`, `unlock`, `overleaf list`, `nlm bind/list`, Settings | Khóa; đổi project xóa trạng thái sync; không có terminal thì từ chối; MCP không link được | ĐẠT (nhánh từ chối) | CHỜ |
| C01 | Biên dịch | CLI, UI, MCP; 4 engine; tiếng Việt; TikZ | Lỗi báo đúng file và dòng, engine sai, thiếu file | ĐẠT | - |
| R01 | Bố cục | `repo init/check/init-lfs` | paper và thesis, không ghi đè, `--strict`, `--all` | ĐẠT | - |
| Y01 | Sync | `pull`, `push`, `sync`, `daemon`, `monitor` | Hai chiều, có tiếng Việt, `--dry-run`, `--force` | ĐẠT (giả lập) | CHỜ |
| Y02 | Sync | Sửa cùng một dòng hai phía | Dừng, không mất nội dung | ĐẠT (giả lập) | CHỜ |
| Y03 | Sync | File mới trong thư mục mới, file xóa, `others/`, file bị ignore, file > 2 MB | Đúng luật | ĐẠT (giả lập) | CHỜ |
| Y04 | Sync | Overleaf không dùng được | Vẫn đẩy GitHub, báo lỗi dễ hiểu, `export-zip` (không ghi đè, không ghi vào repo) | ĐẠT | - |
| G01 | Git | commit, push, `worktrees`, merge nhánh | Nhánh không tồn tại, xung đột, không có remote | ĐẠT | - |
| B01 | Tài liệu tham khảo | `bib list/verify/normalize/enrich/search/read` | Thiếu `.bib`, key thiếu, bị giới hạn (429, CAPTCHA) | ĐẠT (dịch vụ ngoài đang chặn nên chưa kiểm được kết quả thành công) | - |
| O01 | Vật liệu, Orchestra | `materials *`, `orchestra *` | Loại sai, đường dẫn ngoài repo | ĐẠT | - |
| K01 | Skills | `skills *`, bộ skill toàn cục | Skill khóa không xóa được; cài, `--live`, gỡ | ĐẠT (theo repo), - (toàn cục) | - |
| V01 | Phản biện | `review *`, sửa theo vùng chọn | Đã áp dụng thì không áp dụng/từ chối lại; file đã đổi thì dừng | ĐẠT | - |
| N01 | NotebookLM | `nlm status/sync/ask`, ghi chú, nguồn | Chưa liên kết, lỗi đăng nhập, trả lời thật | ĐẠT (nhánh lỗi) | CHỜ |
| T01 | Phiên agent | `remote init-hooks/list/open/publish` | URL không phải http(s), phiên Claude thật | ĐẠT (nhánh lỗi) | - |
| E01 | Orca | `orca *` | Chưa cấu hình, URL sai, bridge thật | ĐẠT (nhánh lỗi) | - |
| W01 | Web IDE | 7 tab, Settings, file mới/sửa/upload/xóa, PDF, terminal, giao diện sáng và tối | Không lỗi console; nội dung repo không chạy như HTML | ĐẠT | - |
| W02 | Bảo vệ web | Origin lạ, Host lạ, token, đường dẫn thoát repo, `.git/` | Bị từ chối | ĐẠT | - |
| M01 | Agent (stdio) | `lgit mcp`, `mcp-config` | Phiên Claude CLI thật | ĐẠT (gọi trực tiếp) | - |
| M02 | Agent (HTTP) | `/mcp?agent=` | Kết nối, audit log | - | - |
| G02 | Plugin | `plugin list/update/reset`, `update` | Không có bản mới; từ chối; sai sha256; bản mới không chạy, cần thư viện khác, không vá được; không có terminal; gỡ gói xóa cả bản cập nhật | ĐẠT (test; tải và chạy thử bản thật của hai dự án) | - |
| U01 | Cập nhật | `update`, `--check`, `--no-tex` | sha256 sai, không có bản mới, gói TeX Live đang chờ hoặc không kiểm được | ĐẠT (giả lập) | - |
| X01 | Gỡ cài | `dnf remove` | Gỡ sạch gói; repo và đăng nhập `gh` còn | - | CHỜ |

## 3. Độ phủ đã chạy (trước release 1.9.0)

| Phần | Đã chạy | Ghi chú |
|---|---|---|
| Test tự động | 421 test, coverage 100% `leafgit/` | `overleaf`, `notebooklm`, `gh`, `dnf` là giả lập |
| E2E trình duyệt | `tests/e2e_playwright.py` đạt | |
| CLI | 69/69 lệnh được gọi (`auth notebooklm` thêm sau, chỉ có test tự động) | Lệnh cần đăng nhập chỉ chạy nhánh lỗi |
| MCP | 57/57 tool được gọi | Như trên |
| Web API | 124/125 route được gọi | Chưa gọi `DELETE /api/auth/github` (tránh đăng xuất `gh` thật) |
| Luồng bấm trên UI | 18/18 đạt | |

"Được gọi" nghĩa là đã chạy ít nhất một nhánh mà không có traceback hay HTTP 500; không có nghĩa mọi tham số đã được thử.

## 3b. Tài khoản thật (2026-12-08)

Chạy với project Overleaf `test`, repo `leafgit-sync-test` và notebook `leafgit-test`. Chưa tính vào cột "Bản cài" của 1.9.0.

| Ca | Nội dung | Mã chạy | Kết quả |
|---|---|---|---|
| A02, A03 | Đăng nhập Overleaf và NotebookLM bằng Firefox | Bản cài 1.8.0 | ĐẠT |
| L01 | Liên kết và khóa project Overleaf qua Web API | Bản cài 1.8.0 | ĐẠT |
| Y01 | `pull` khớp từng byte; `sync` đẩy thư mục mới, tiếng Việt, không gửi `others/`; kéo sửa đổi từ Overleaf | Bản cài 1.8.0 | ĐẠT, lộ lỗi Q31 |
| Y02 | Sửa cùng dòng hai phía: dừng, hai bản còn nguyên; giải quyết theo hướng dẫn rồi sync | Bản cài 1.8.0 | ĐẠT |
| Y01 | Sửa chỉ trên Overleaf thì không gửi ngược (Q31) | Mã nguồn 1.9.0 | ĐẠT |
| Y03 | Xóa file ở máy thì xóa trên Overleaf; project trở về giống hệt bản sao lưu | Mã nguồn 1.9.0 | ĐẠT |
| L01, N01 | Liên kết và khóa notebook; `nlm sync`, `nlm ask` trả lời thật kèm trích dẫn | Bản cài 1.8.0 | ĐẠT, lộ lỗi Q32 |
| N01 | Mất danh sách nguồn ở máy rồi `nlm sync`: không tải trùng (Q32) | Mã nguồn 1.9.0 | ĐẠT |

Chưa chạy thật: `push --force`, `daemon`, đẩy GitHub trong cùng lần sync, file > 2 MB, ảnh.

## 3c. Bản cài 1.9.0 (2026-12-08)

Chỉ chạy phần 1.9.0 thay đổi; cột "Bản cài" đầy đủ để dành cho 1.10.0.

| Kiểm | Kết quả |
|---|---|
| `lgit --version`, `info`, `down`, `up`, phiên bản server | Đạt |
| GitHub, Overleaf còn đăng nhập sau update | Đạt |
| Sync không đẩy ngược (thêm và xóa document trên project `test`), Overleaf giống hệt ban đầu sau khi thử | Đạt |
| `lgit nlm sync --materials` không tải trùng | Đạt |
| `export-zip`; hỏi NotebookLM khi chưa liên kết trả trích đoạn cục bộ | Đạt |
| Thêm project không có Overleaf ID; tên project và BibTeX chứa HTML không chạy; terminal web | Đạt |
| Settings → Updates có dòng TeX Live | Đạt; xem Q36 |
| Nâng gói TeX Live thật (cần sudo) | Chưa chạy: đang 0 gói chờ |

## 3d. 1.10.0 trước release: hai container podman (2026-12-09)

RPM do CI build (`dev` fa782c5), cài vào hai container `fedora-toolbox:45`: "PC" chạy `sshd`, "laptop" nối bằng SSH thật. `toolbox run` được giả bằng một script vì container chính là toolbox.

| Kiểm | Kết quả |
|---|---|
| Từ chối khi chưa `serve on`; `connect` lấy đúng project của PC | Đạt |
| `connect` tự bật server trên PC, server sống sau khi phiên SSH đóng | Đạt |
| Giết phiên SSH, đóng băng PC hơn 60 s: tự nối lại; ngắt chủ động thì không tự nối | Đạt |
| Terminal chạy trên PC, gắn lại thấy output sinh ra lúc đóng trang; token không có trong terminal | Đạt |
| Duyệt thư mục và biên dịch trên PC | Đạt |
| Cookie giả đi qua SSH stdin bị từ chối, không lưu | Đạt |
| `lgit plugin update` (cả hai, bằng sudo), trả lời "no", `reset` | Đạt |
| `dnf remove` khi có plugin đã cập nhật: không còn `/usr/lib/leafgit`, `/var/lib/leafgit`; cấu hình còn | Đạt; cổng trung chuyển đang chạy không bị tắt (đã ghi ở Uninstall) |

Chưa kiểm: hai máy thật, Tailscale/ZeroTier thật, đăng nhập bằng Firefox thật cho server, ngủ máy thật.

## 3e. Bản phát hành 1.10.0 (2026-12-09)

RPM tải từ GitHub Release v1.10.0 (sha256 `3a650abc…`).

| Kiểm | Nơi chạy | Kết quả |
|---|---|---|
| `lgit update` từ 1.9.0 lên 1.10.0, server khởi động lại | container | Đạt |
| `connect` bật server trên PC, token bắt buộc, tự nối lại, terminal gắn lại | 2 container | Đạt |
| Cập nhật plugin: trả lời "no" không chạy gì; "yes" tải, thử, cài | container | Đạt |
| `dnf remove`: không còn `/usr/lib/leafgit`, `/var/lib/leafgit`, `/usr/bin/lgit` | container | Đạt |
| `.agents/` không lên Overleaf (project `test` giống hệt trước khi sync) | giải nén RPM, tài khoản thật | Đạt |
| NotebookLM sync không trùng, trả lời có trích dẫn; `export-zip` không chứa file riêng | giải nén RPM, tài khoản thật | Đạt |
| `lgit update` trên toolbox của tác giả (cần mật khẩu sudo) | máy tác giả | **Chưa: tác giả tự chạy** |

## 3f. 1.11.0 trước release (2026-12-09)

RPM do CI build (`dev` 6d8e476), cài trong hai container.

| Kiểm | Kết quả |
|---|---|
| Template (kể cả `.agents`) và `latexdiff` có trong bản cài | Đạt |
| `lgit new` với `article`, `ieee`, `thesis`: biên dịch được; trùng tên bị từ chối | Đạt |
| Máy chưa cấu hình Git: dừng với hướng dẫn của Git, không để lại thư mục | Đạt |
| Ticket: tạo, `approve` không có terminal bị từ chối, nộp, duyệt, diff theo từ | Đạt |
| `export-rebuttal --with-latexdiff`: hai file `.tex` biên dịch được | Đạt |
| Qua cổng trung chuyển: New Project, Issues, nội dung HTML trong ticket không chạy | Đạt |

Còn mở (mức C): ở trang server rộng 1400 px, tên nhánh bị cắt còn vài chữ và chữ "LeafGit" bị ẩn; tab Issues hiện khung PDF trắng khi chưa biên dịch.

## 3g. Bản phát hành 1.11.0 (2026-12-09)

`leafgit-1.11.0-1.noarch.rpm`, sha256 `19584f134c33ff45a75e5d6b51f85a80a7b57201b58fd97fa027bd85b797dc1c`. Hai container podman: hạ về 1.10.0 rồi nâng bằng chính `lgit update`.

| Kiểm | Kết quả |
|---|---|
| `lgit update` 1.10.0 → 1.11.0 (`--no-tex --no-plugins`) ở cả hai máy; `rpm -V` sạch | Đạt |
| Nối laptop ↔ PC; PC trả 401 khi không có token; cổng trung chuyển trả 403 với Host/Origin lạ | Đạt |
| Giết phiên SSH phía PC: trả 502 rồi tự nối lại | Đạt |
| Terminal trên PC không thấy token; mở lại trang vẫn thấy output sinh ra lúc rời đi | Đạt |
| `lgit new` ba template: biên dịch được; trùng tên bị từ chối | Đạt |
| Ticket: tạo, nộp qua MCP, `approve` không có terminal bị từ chối, duyệt trong terminal; `write_latex_file` không ghi được ticket | Đạt |
| `export-rebuttal --with-latexdiff`: hai file `.tex` biên dịch được, `repo check` không báo | Đạt |
| Web qua cổng trung chuyển: New Project, Issues, HTML trong ticket không chạy | Đạt |
| `dnf remove`: hết `/usr/lib/leafgit`, `/var/lib/leafgit`, `/usr/bin/lgit`; cấu hình trong home còn nguyên | Đạt |
| Tài khoản thật (RPM giải nén, không cài; config riêng): `lgit new --from-overleaf` project thử, biên dịch được; ID bịa bị từ chối | Đạt |

Không kiểm lại trên bản này: hỏi đồng ý khi cập nhật plugin (cả hai plugin đang mới nhất; mã không đổi so với 1.10.0, đã kiểm ở 3e); sync Overleaf/NotebookLM với tài khoản thật (đã kiểm ở 3e).

Chưa kiểm: hai máy vật lý, Tailscale/ZeroTier thật, đăng nhập Firefox thật cho server, laptop ngủ thật; bản cài trên toolbox của tác giả (cần mật khẩu sudo).

## 3h. Bản cài 1.11.0 trên toolbox của tác giả (2026-12-09)

| Kiểm | Kết quả |
|---|---|
| `rpm -V`, `lgit info`, `auth status`, `status`, `repo check`, `compile`, `plugin list`, `serve status`, `connect list`, `issue list`, `update --check`, `nlm status`, `skills list` | Đạt |
| Playwright: tám tab của Web IDE, không lỗi JavaScript hay HTTP | Đạt |
| Chat ở tab Sessions | **Lỗi Q42** |
| Bôi đen → AI sửa | **Lỗi Q43** |

| Mã | Mức | Mô tả | Trạng thái |
|---|---|---|---|
| Q42 | B | Chat không bao giờ có câu trả lời: tin nhắn vào hàng đợi mà không tiến trình nào đọc | Đã sửa trên `dev`, chưa phát hành |
| Q43 | B | Sửa đoạn bôi đen đứng mãi ở trạng thái chờ, cùng nguyên nhân; chat hiện cả lệnh nội bộ | Đã sửa trên `dev`, chưa phát hành |

Kiểm bản sửa từ mã nguồn (cổng riêng, bài tạm) với `claude` thật: đề xuất sau vài giây, yêu cầu tiếp, hỏi không sửa, **Approve** mới ghi file, **Reject** không đổi file, chat trả lời và nhớ lượt trước. `agy` và `codex` chỉ kiểm bằng bản giả.

## 3i. Ma trận kiểm thử tự động và agent eval (2026-12-09, trên `dev`)

Ma trận sinh từ mã nguồn và đo độ bao phủ bằng cách chạy: mỗi lệnh `lgit`, route HTTP, công cụ MCP và handler `on*`/listener của trang đều phải có ít nhất một ca chạm tới, nếu không thì job fail. Chi tiết và danh sách ca: [TEST_MATRIX.md](TEST_MATRIX.md). Chạy: `python tests/qa/run_matrix.py --out matrix-report --doc docs/TEST_MATRIX.md` (CI: job `test-matrix`). Agent eval bằng coder_eval nằm ở `tests/evals/` (job `agent-evals`, chỉ chạy `plan` trừ khi kích hoạt tay).

| Bề mặt | Ca | Lỗi | Thiếu |
|---|---|---|---|
| CLI (`lgit`, tiến trình thật) | 214 | 0 | 0 |
| HTTP, WebSocket, MCP | 418 | 0 | 0 |
| Web IDE (Playwright) | 274 | 0 | 0 |

"100%" nghĩa là mọi mục đã liệt kê đều được chạy; phần ngoài phạm vi (tài khoản thật, Firefox của host, `sudo`, nối hai máy, agent thật) nằm trong mục "NOT_COVERED" của TEST_MATRIX.md.

### Phạm vi của "100%" (đo được, không phải lời hứa)

| Lớp | Đo bằng | Kết quả (2026-12-09) |
|---|---|---|
| Dòng mã của `leafgit/` | `pytest` (cổng 100%) | 100% (10589 dòng) |
| Nhánh `if`/vòng lặp của `leafgit/` | `pytest` (cổng 100%, `branch = true`) | 100% (2634 nhánh) từ 1.12.1; trước đó 88 nhánh chưa có test, đã bổ sung trong `tests/test_branches_{a,b,c}.py` |
| Lệnh CLI, route HTTP/WS, công cụ MCP, handler của trang | `tests/qa/run_matrix.py` | 100% mục được chạm ít nhất một lần, có ca thành công và ca từ chối |
| Dịch vụ ngoài (Firefox host, `zenity`, `sudo dnf`, `ssh`, `gh`) | `tests/test_desktop.py`, `test_updates.py`, `test_plugins.py`, `test_remote.py`, bản giả trong sandbox | Chạy với bản giả, không chạy thật |
| Tài khoản thật (GitHub, Overleaf, NotebookLM) | Kiểm tay có chỉ định ở mục 3b, 3c, 3e | Chỉ trên project/notebook thử |
| Agent thật | `tests/evals/` (đã chạy tay với `claude`: 9/9 bài sản phẩm, 4/4 MCP; kích hoạt skill chưa ổn định) | CI chỉ chạy `plan` |
| Nối hai máy thật qua SSH | Chưa kiểm | Cần laptop thật |

Không có phép đo nào chứng minh "không sót tổ hợp thao tác nào": độ phủ dòng và nhánh chỉ cho biết mỗi nhánh được chạy ít nhất một lần.

## 4. Lỗi

Mức: A = mất dữ liệu hoặc lỗ hổng, B = tính năng hỏng, C = khó hiểu hoặc hiển thị. Đã sửa nghĩa là sửa trong 1.9.0 kèm test, **chưa** kiểm lại trên bản cài.

### 4.1. Đã sửa

| Mã | Ca | Mức | Mô tả | Trạng thái |
|---|---|---|---|---|
| Q01 | W02 | A | Nội dung repo (commit message, tên file, nhánh, phản hồi review) được chèn thẳng vào HTML của Web IDE, nơi có terminal | Đã sửa |
| Q02 | M01 | A | MCP ghi được vào `.git/` (hooks), `.claude/`, `.leafgit/` | Đã sửa |
| Q03 | T01 | A | Lưu được URL `javascript:` làm link phiên remote | Đã sửa |
| Q04 | F05 | A | Thay thế toàn bộ bằng mẫu khớp chuỗi rỗng (regex như `x*`, hoặc gọi API với ô tìm rỗng) làm hỏng file | Đã sửa |
| Q05 | O01 | A | Đăng ký hình, ghim file trỏ ra ngoài repo | Đã sửa |
| Q06 | V01 | B | Từ chối một sửa đổi đã áp dụng được ghi là "rejected" dù file đã đổi; áp dụng lần hai báo sai lý do | Đã sửa |
| Q07 | C01 | B | Tiêu đề và TikZ tiếng Việt không biên dịch được | Đã sửa |
| Q08 | M01 | B | `switch_project` báo lỗi / HTTP 500 | Đã sửa |
| Q09 | M01 | B | Không có tool liệt kê file | Đã sửa (`list_project_files`) |
| Q10 | N01 | B | Thông báo chỉ tới tool không tồn tại (`notebooklm_bind`) | Đã sửa |
| Q11 | A02 | B | Lỗi đăng nhập bảo chạy lệnh không có trên PATH, in JSON thô | Đã sửa |
| Q12 | B01 | B | Bị giới hạn mà không báo (Semantic Scholar 429, trang xác minh của Google Scholar báo "không tìm thấy") | Đã sửa |
| Q13 | B01 | B | Thiếu `.bib` mà báo mọi trích dẫn hợp lệ; tạo `bib_knowledge.json` rỗng | Đã sửa |
| Q14 | C01 | B | Engine sai gây traceback / HTTP 500; auto-fix phản biện HTTP 500 | Đã sửa |
| Q15 | V01 | B | Nhận xét lưu không có đuôi `.md` thì không hiện | Đã sửa |
| Q16 | P01 | B | Nhận thư mục project không tồn tại; chu kỳ daemon âm | Đã sửa |
| Q17 | F02 | B | Web không thêm được project nếu không có Overleaf ID | Đã sửa |
| Q18 | S01 | C | Cổng bị chương trình không phải web chiếm thì báo lỗi chung chung; `up --port 0` gây hiểu nhầm | Đã sửa |
| Q19 | I02 | C | Cảnh báo pydantic trong log server | Đã sửa |
| Q20 | G01 | C | Merge nhánh không tồn tại báo "xung đột" | Đã sửa |
| Q21 | E01 | C | Nhận URL bridge Orca sai | Đã sửa |
| Q22 | W01 | C | Giao diện sáng không đều | Đã sửa |
| Q23 | W01 | C | Terminal web xuống dòng sai độ rộng | Đã sửa |
| Q24 | W01 | C | File `.xdv` hiện trong cây file | Đã sửa |
| Q31 | Y01 | B | File vừa kéo từ Overleaf bị gửi ngược lại: báo sai số file đã đẩy và ghi thừa lên Overleaf | Đã sửa, đã kiểm thật |
| Q32 | N01 | B | Tài liệu đã có trong notebook bị tải lên lần nữa thành bản trùng (liên kết lại, máy thứ hai) | Đã sửa, đã kiểm thật |
| Q33 | W01 | B | Job trong terminal web bị đứng khi không trình duyệt nào kết nối và job in nhiều | Sửa trong 1.10.0 (**1.9.0 chưa có**) |
| Q34 | N01 | B | Nhận nguồn có sẵn chỉ theo tên file nên có thể âm thầm bỏ qua file khác nội dung (agent nhánh main tìm ra) | Sửa trong 1.10.0 (**1.9.0 chưa có**) |
| Q35 | Y04 | C | Overleaf hỏng mà đẩy GitHub cũng lỗi thì chỉ thấy lỗi GitHub (agent nhánh main tìm ra) | Sửa trong 1.10.0 (**1.9.0 chưa có**) |
| Q36 | W01 | C | Sau `lgit update`, Settings → Updates còn hiện bản mới nhất cũ tới 24 giờ | Sửa trong 1.10.0, tìm thấy trên bản cài 1.9.0 |
| Q37 | G02 | C | `dnf remove` để lại bytecode trong `/usr/lib/leafgit` khi LeafGit từng chạy bằng root | Sửa trong 1.10.0, CI kiểm |
| Q38 | W01 | C | Lệnh gọi sang host hỏng khi đứng ở thư mục chỉ toolbox có | Sửa trong 1.10.0 |
| Q39 | Y01 | B | Thư mục `.agents/` của repo bị đồng bộ lên Overleaf, đồng tác giả đọc được ghi chú của agent | Sửa trong 1.10.0 |
| Q40 | W01 | B | Cookie Overleaf đi qua tham số dòng lệnh khi đăng nhập, user khác trên máy đọc được | Sửa trong 1.10.0 |
| Q41 | G02 | A | Cập nhật plugin chạy mã vừa tải trước khi hỏi, kể cả khi trả lời "no", ngay sau sudo (agent nhánh main tìm ra) | Sửa trong 1.10.0 |
| Q44 | B | Ghi file qua `/api/file` mất dữ liệu: route không tồn tại, Web UI báo lưu thành công | Đã sửa trên `dev` |
| Q45 | C | Mục "Open Live Model Pool" trong palette không làm gì (mã chết) | Đã gỡ trên `dev` |
| Q46 | C | Nén phiên chat xóa các file đã ghim | Đã sửa trên `dev` |
| Q47 | C | `bib normalize` với file không có trả 500 | Đã sửa trên `dev` (502/404 rõ ràng) |
| Q48 | B | Công cụ MCP ghi được vào cấu hình LeafGit nằm trong bài | Đã sửa trên `dev` |
| Q49 | C | Ngắt kết nối MCP SSE giữa chừng in traceback | Đã sửa trên `dev` |
| Q50 | B | Terminal web: sau khi đổi qua lại claude/agy/codex/shell, mỗi phím gõ bị gửi nhiều lần | Đã sửa trên `dev` |
| Q51 | C | Chọn file `.bib` rỗng vẫn giữ mục cũ được chọn (Delete/Sync tác động nhầm) | Đã sửa trên `dev` |
| Q52 | B | Commit trong lúc Web UI làm mới trạng thái báo `index.lock` (git status giữ khóa) | Đã sửa trên `dev` (`--no-optional-locks`) |
| Q53 | B | Thiếu nút commit riêng và push trên Web UI, thiếu `lgit git commit/push` | Đã thêm trên `dev` |
| Q54 | C | `/api/git/commit` mặc định `push=true` | Đổi mặc định thành `false` trong 1.12.0 |
| Q55 | C | `/ws/pty` có nhánh thoát không thể xảy ra (`stop_event`) | Đã gỡ trong 1.12.1 |

### 4.2. Còn mở

| Mã | Ca | Mức | Mô tả |
|---|---|---|---|
| Q25 | M01 | C | `grep_project`: cột tính theo dòng gốc, nội dung trả về đã cắt khoảng trắng |
| Q26 | C01 | C | `raw_log_excerpt` có thể bắt đầu giữa từ |
| Q27 | B01 | C | `list_references` trả `raw_bibtex` đã định dạng lại |
| Q28 | M01 | C | Một số mô tả tool khó hiểu; chưa có tool liệt kê review và sửa theo vùng chọn |
| Q29 | M01 | C | MCP `serverInfo.version` là version của thư viện, không phải của LeafGit |
| Q30 | W01 | C | Còn mã JavaScript không dùng (model pool, ghim ngữ cảnh) |
