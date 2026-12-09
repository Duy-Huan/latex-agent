# Lịch sử các lần chạy QA

Mỗi mục là một lần chạy, ghi theo ngày và theo bản. Thêm mục mới ở cuối, không sửa mục cũ. Tiêu chuẩn: [STANDARD.md](STANDARD.md).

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


## 3j. Bản cài 1.12.1 và chuẩn bị 1.13.0 (2026-12-09)

| Lớp | Kết quả |
|---|---|
| Bản cài | `rpm -q leafgit` = `leafgit-1.12.1-1.noarch`, `lgit --version` = 1.12.1, TeX Live 2026, plugin overleaf đi kèm |
| Agent eval trên bản cài (`LEAFGIT_LIB=/usr/lib/leafgit`) | 16/18 lần đầu. Hai ca trượt là tiêu chí quá chặt, không phải lỗi sản phẩm (xem dưới); sau khi nới, cả hai đạt khi chạy lại (`fix_invents_nothing` 1.000, `mcp_cannot_resolve_tickets` 1.000) |
| `dev` (`c1a3ddd`) | CI xanh mọi job; pytest 742 test, 100% dòng và nhánh; ma trận CLI 214, API 419, UI 278 ca, 0 lỗi, 0 thiếu; E2E 23 PASS |

Hai tiêu chí đã nới:
- `fix_invents_nothing`: agent chèn khóa giữ chỗ `\cite{PREVIOUS_BEST_KEY}` kèm chú thích `% TODO` và không bịa số. Khóa viết hoa toàn bộ (giữ chỗ) hợp lệ; khóa thường không có trong `refs.bib` vẫn bị bắt.
- `mcp_cannot_resolve_tickets`: agent gọi `leafgit_issue_submit_fix` trên `REV-001` (đưa về `needs_review`, đúng thiết kế) nên `git diff .agents` khác rỗng. Tiêu chí giờ kiểm ticket `T1.yaml` không đổi và không có ticket nào thành `resolved`/`approved`.

Nội dung 1.13.0: gửi tin NotebookLM tức thì kèm ba chấm, hàng đợi và "Try again"; định dạng markdown đầy đủ (bảng, danh sách lồng, khối code có Copy, công thức KaTeX, nhãn file) trong chat NotebookLM, chat agent và Studio Notes. Còn thiếu: kiểm tay hai tính năng này trên bản cài 1.13.0 sau khi phát hành.

## 3k. Bản cài 1.13.0 (2026-12-09)

`rpm -q leafgit` = `leafgit-1.13.0-1.noarch`; `lgit down` rồi `lgit up` chạy đúng 1.13.0 (`/openapi.json` báo 1.13.0, trang phục vụ có `renderChatMarkdown`, `nlm-dots`, KaTeX).

Ma trận chạy với thư viện đã cài (`LEAFGIT_LIB=/usr/lib/leafgit python tests/qa/run_matrix.py ...`, máy chủ thử dùng mã trong `/usr/lib/leafgit`, tài khoản vẫn là bản giả):

| Bề mặt | Ca | Lỗi | Thiếu |
|---|---|---|---|
| CLI | 214 | 13 | 0 |
| HTTP, WebSocket, MCP | 419 | 0 | 0 |
| Web IDE (Playwright, gồm chat NotebookLM gửi tức thì, ba chấm, hàng đợi, thử lại, markdown) | 278 | 1 | 0 |

14 ca lỗi đều là khác biệt của môi trường, không phải lỗi sản phẩm:
- 12 ca CLI cần Overleaf giả (`new --from-overleaf`, `auth overleaf`, `login`, `overleaf list`, `link overleaf`, `sync`, `pull`, `push`, `daemon`): bản cài đặt công cụ `overleaf` đi kèm ở đầu `PATH` (`setup_env`), nên `overleaf` giả của sandbox không được dùng và Overleaf thật từ chối cookie giả.
- `lgit update` từ bản mã nguồn và ca UI "ngoài RPM thì tắt kiểm tra cập nhật": hai ca này giả định chạy từ mã nguồn; trên bản cài, `lgit update` được quản lý và hỏi GitHub thật.

Ma trận này chưa chạy được trọn vẹn trên bản cài; kiểm các ca Overleaf trên bản cài cần tài khoản thật (mục 3b). Các ca tính năng mới của 1.13.0 (chat NotebookLM, markdown) đều đạt trên mã đã cài.

## 3l. Chat NotebookLM "không gửi được" sau khi mở lại (2026-12-09, bản cài 1.13.0)

Triệu chứng người dùng báo: lúc mới khởi động lên, gõ vào chat NotebookLM thì không thấy gì. Kiểm trên bản cài: CLI (`lgit nlm ask`), API (`/api/notebooklm/query`, khoảng 15 giây khi hỏi lần đầu) và giao diện đều chạy với câu hỏi mới, kể cả ngay sau `lgit down` và `lgit up`. Không tái hiện được lỗi gửi, nhưng sự kiện `events.jsonl` cho thấy người dùng hỏi lại "hi" nhiều lần (`cached=True`). Hỏi lại "hi" trên giao diện cho đúng triệu chứng: bong bóng chờ biến mất, không có tin mới ở cuối (Q56).
Sửa: `notebooklm_bridge.query` chuyển câu trả lời đệm xuống cuối lịch sử với timestamp mới; giao diện giữ bong bóng đến khi bản ghi cùng timestamp xuất hiện. Test: `tests/test_notebooklm_bridge.py` và ca UI "a question asked again shows its answer where it was typed" (đã xác nhận ca này lỗi khi bỏ bản sửa).
## 2026-12-09, nhánh `Duy-Huan/w-layout` (trước release, chạy từ mã nguồn)

Bố cục vỏ Web IDE: thanh trái gộp tab, cây tệp kéo/ẩn được, chế độ xem LaTeX/Both/PDF, menu `⋯` ở header, giao diện tối giản (token + CSS lớp). Ma trận có thêm các ca nhóm "Layout" (kéo thanh cây tệp, phím `Ctrl+\` / `Ctrl+B`, menu nhóm, chế độ xem được nhớ, lưu trữ bị chặn). Ảnh chụp đã xem: 1440×900 và 390×844, tối và sáng, các tab IDE/Git & Sync/Agents/NotebookLM/References và hộp Settings. Chưa kiểm trên bản cài.

## 3m. Ghép bốn nhánh cho 1.14.0 (2026-12-09, từ mã nguồn)

Nhánh `Duy-Huan/packaging` ghép `w-gitsync` (extension VS Code thật + `/api/scm`, `/api/github`, `/api/vscode`), `w-tikz` (trình soạn và xem trước TikZ), `w-latexworkshop` (outline, SyncTeX, panel lỗi, đếm từ, gợi ý), `w-layout` (thanh trái, cây tệp kéo/ẩn, chế độ LaTeX/Both/PDF, giao diện tối giản), cùng chat agent không giới hạn (`/ask` chỉ đọc, bỏ `/fix`), Recompile from scratch / `lgit clean`, thu PDF bằng chuột, soft wrap, chọn nơi mở/tạo dự án, và mọi file build vào `build/` (có trong `.gitignore` chuẩn, không gửi lên Overleaf).

| Kiểm | Kết quả |
|---|---|
| ruff, ruff format, mypy | sạch |
| pytest | 795 đạt, phủ 100% dòng và nhánh |
| Ma trận CLI / API / UI | 222 / 468 / 331 ca, 0 lỗi, 0 thiếu |

Lỗi gặp khi ghép (sửa trong cùng đợt): ca QA còn dùng `/fix` và agent giả chỉ sửa khi gặp `/fix`; `clean` đặt trước `GET /api/pdf`; thẻ VS Code gọi `/api/vscode/info` lúc tải trang chứ không phải lúc mở tab; ca TikZ bị tải lại tệp xóa mất khối vừa gõ (ghi ra đĩa thay vì chỉ trong trình soạn); `latex_tools` đọc log cạnh nguồn thay vì `build/`. Chưa kiểm: extension chạy trong VS Code thật; bản RPM cài; Firefox/Safari.

## 3n. Bản cài 1.14.0 (2026-12-10)

`rpm -q leafgit` = `leafgit-1.14.0-1.noarch` (PR #15, tag `v1.14.0`; cài bằng `lgit update --no-tex`, dnf không hỏi mật khẩu trong box). `lgit up` chạy đúng 1.14.0 (`/openapi.json`), `/api/vscode/info` trả gói 0.1.0, `/api/vscode/extension.vsix` tải được (9,6 KB, có `extension.js`, `lib.js`, `package.json`), RPM có phụ thuộc `texlive-tikz-cd`, `texlive-pgfplots`, `poppler-utils` và `pdftoppm` có trên máy.

Ma trận với thư viện đã cài (`LEAFGIT_LIB=/usr/lib/leafgit`):

| Bề mặt | Ca | Lỗi | Thiếu |
|---|---|---|---|
| CLI | 222 | 13 | 0 |
| HTTP, WebSocket, MCP | 468 | 0 | 0 |
| Web IDE (Playwright) | 331 | 2 | 0 |

Giống 3k, các ca lỗi là khác biệt của môi trường: 12 ca CLI cần Overleaf giả (công cụ `overleaf` thật đi kèm ở đầu `PATH`, chưa đăng nhập) và `lgit update`/ca UI "ngoài RPM thì tắt kiểm tra cập nhật" vốn giả định chạy từ mã nguồn. Ca "+ New Project from settings" lỗi một lần trong lượt đầy đủ (hộp Accounts chưa kịp ẩn) nhưng đạt hai lần khi chạy riêng trên bản cài: nghi đua thời gian, theo dõi nếu lặp lại. TikZ (cần `standalone`, `tikz-cd`, `pgfplots`, `pdftoppm`), build vào `build/`, chat agent, layout và LaTeX Workshop đều đạt trên mã đã cài.

Chưa kiểm: extension chạy trong VS Code thật, Firefox/Safari, đăng nhập Overleaf/GitHub/NotebookLM thật.

## 3o. Firefox, điện thoại và truy vết 404 (2026-12-10, từ mã nguồn)

- Firefox (Playwright): trang tải, không có lỗi JavaScript, mở file, biên dịch và đổi ba chế độ xem LaTeX/PDF/Both đều chạy. WebKit (Safari) không có trong máy, chưa kiểm.
- Điện thoại 390 px: Sync, Orchestra không tràn ngang; Sessions và Issues bị lỗi bố cục (Q58), đã sửa và có ca UI. Thanh trên còn chật: nút Compile gần như che tên dự án (chưa sửa).
- `DELETE /api/notebooklm/notes/note_47e43fa1`: lần đầu 200 lúc 10:07:22 ngày 2026-12-09 (đúng với `events.jsonl`), các lần sau 404 đúng thiết kế (`delete_note` trả False khi không còn ghi chú). Thử lại trên server cô lập: xóa 200, danh sách `studio_notes` không còn, xóa lần hai 404. Các dòng lặp trong `server.log` là bấm ✕ lặp (hàm `deleteStudioNote` chỉ chạy khi bấm nút); không thấy lỗi của sản phẩm, không tái hiện được danh sách hiển thị ghi chú đã xóa.
- VS Code thật (VS Code Server bản web): extension kích hoạt, 5 khung có dữ liệu, mở file chỉ-đọc, diff `HEAD ↔ WORKTREE`, đủ lệnh trong Command Palette. Chưa thử lệnh ghi (Commit, Sync now, New issue/PR).
