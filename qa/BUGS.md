# Lỗi tìm thấy bằng QA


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
| Q56 | B | Hỏi lại một câu đã hỏi trong NotebookLM thì chat không hiện gì mới: câu trả lời lấy từ bộ nhớ đệm nằm ở chỗ cũ, giao diện bỏ bong bóng chờ vì thấy câu đó "đã có", nên trông như chat không gửi được (hay gặp nhất với "hi" ngay sau khi mở lại) | Sửa trên `dev` (câu trả lời đệm chuyển xuống cuối lịch sử với timestamp mới; giao diện chỉ bỏ bong bóng khi đúng bản ghi đó đã hiện) |
| Q57 | B | Gõ hoặc chọn `/remote-control`, `/leafgit-remote`, `/compact`... trong khung chat: agent chạy không có terminal (`claude -p`) nên lệnh không có tác dụng và model trả lời "chưa cài lệnh" (menu `/` còn mời chọn chúng) | Sửa trên `dev` (chat từ chối kèm hướng dẫn dùng CLI Terminal; menu chỉ cho biết lệnh chạy ở terminal) |
| Q58 | B | Trên điện thoại (390 px) tab Sessions xếp ba cột ngang: danh sách 288 px, chat còn khoảng 60 px và ngăn terminal 375 px nằm ngoài màn hình, nên không chat được; tab Issues cũng tràn. Sửa: dưới 768 px các khung xếp dọc (CSS trong `index.html`); ca UI "on a phone the chat has room" trong flow `session_list`. Tìm thấy khi chụp ảnh điện thoại sau khi phát hành 1.14.0 (chưa có trong bản phát hành). |
| Q59 | A | Dự án có `.gitignore` đời cũ (không có `/build/`): `build/main.pdf`, `.aux`, `.log` bị bản sao lưu tự động hoặc `LeafGit: Commit all changes` commit vào repo. Tìm thấy khi thử lệnh Commit của extension trong VS Code thật. Sửa: `build/` tự ghi `build/.gitignore` (`*`) khi biên dịch; test `test_build_folder_ignores_itself_in_git`. |

### 4.2. Còn mở

| Mã | Ca | Mức | Mô tả |
|---|---|---|---|
| Q25 | M01 | C | `grep_project`: cột tính theo dòng gốc, nội dung trả về đã cắt khoảng trắng |
| Q26 | C01 | C | `raw_log_excerpt` có thể bắt đầu giữa từ |
| Q27 | B01 | C | `list_references` trả `raw_bibtex` đã định dạng lại |
| Q28 | M01 | C | Một số mô tả tool khó hiểu; chưa có tool liệt kê review và sửa theo vùng chọn |
| Q29 | M01 | C | MCP `serverInfo.version` là version của thư viện, không phải của LeafGit |
| Q30 | W01 | C | Còn mã JavaScript không dùng (model pool, ghim ngữ cảnh) |

## Chat và CLI Terminal (nhánh `Duy-Huan/w-remote`, chưa phát hành)

Mức như trên. "Đã sửa" ở đây là sửa kèm test với CLI giả, chưa kiểm trên bản cài hay tài khoản thật.

| Mã | Mức | Mô tả | Trạng thái |
|---|---|---|---|
| RC01 | B | `/remote-control` và `/leafgit-remote` trong chat Web UI không làm gì: chat chạy CLI không có terminal | Đã sửa |
| RC02 | B | Nút `/remote` và Connect Remote gửi `/remote-control` + `\n` vào PTY đang mở, kể cả shell hay CLI khác | Đã sửa |
| RC03 | A | Lệnh `/...` lạ trong chat được gõ vào PTY đang mở, kể cả shell (trang không còn gửi; API `messages` với `pty_session_id` vẫn còn) | Đã sửa trên trang |
| RC04 | B | Mỗi tin nhắn Codex là một phiên mới (không nhớ gì); id hội thoại của agy mất khi server khởi động lại | Đã sửa |
| RC05 | C | Lượt từ hook của terminal không vào đúng chat (id có và không có dấu `-`); lượt chat bị hook ghi thành phiên thứ hai | Đã sửa |
| RC06 | C | Menu `/` liệt kê lệnh CLI không có (`/cost`, `/approvals`, `/help` của Codex, `/plan`, `/compact`, `/review` của agy) | Đã sửa |
