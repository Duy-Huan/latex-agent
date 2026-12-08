# QA-QC LeafGit trên toolbox thật

Kiểm thử bản **cài từ GitHub Release** trong toolbox `ai-agents`, với tài khoản thật. Chạy từ venv hay container tạm không được tính là đạt.

## Quy ước

- Trạng thái: `-` chưa chạy, `ĐẠT`, `LỖI` (kèm mã lỗi), `CHỜ` (cần người dùng).
- Chỉ ghi vào project Overleaf `test`, notebook thử do người dùng chọn và repo `leafgit-test*`. Ca "phải bị từ chối" dùng ID bịa.
- Không ghi token, cookie hay mật khẩu vào file này.
- Vòng lặp: ghi lỗi → sửa kèm test → bản vá vào `dev` → agent nhánh main review và release → `lgit update` → chạy lại ca lỗi và các ca liên quan.
- Đạt khi mọi ca đều `ĐẠT` trên cùng một bản release và không còn lỗi mở.

## Ca kiểm thử

| Mã | Nhóm | Nội dung | Kết quả mong đợi | Trạng thái |
|---|---|---|---|---|
| I01 | Cài đặt | Tải RPM, đối chiếu sha256, `sudo dnf install` theo README | Cài được, không gỡ gói nào | CHỜ |
| I02 | Cài đặt | `lgit --help`, `lgit info`, `overleaf`, `notebooklm --version` | Chạy được, không có cảnh báo lạ | - |
| S01 | Server | `lgit up`, `info`, `logs`, `down`, chạy lặp lại | Đúng trạng thái, chỉ nghe 127.0.0.1 | - |
| S02 | Server | Đóng terminal đã chạy `up` | Server vẫn sống | - |
| S03 | Server | Cổng bận, `--port`, log khởi động | Báo lỗi rõ; log sạch | - |
| P01 | Project | `register`, `ps`, `project use`, `unregister` | Đúng, không đụng file | - |
| P02 | Project | Open Project bằng zenity và bằng đường dẫn | Đăng ký đúng repo | - |
| A01 | Đăng nhập | `gh` đang đăng nhập được nhận ra | Settings hiện đúng tài khoản | - |
| A02 | Đăng nhập | Overleaf bằng Firefox | Cookie được lưu và dùng được | CHỜ |
| A03 | Đăng nhập | NotebookLM bằng Firefox | Danh sách notebook hiện ra | CHỜ |
| L01 | Liên kết | Chọn và khóa Overleaf, notebook trên UI và CLI | Khóa được; MCP không link/unlock được | - |
| C01 | Biên dịch | Compile project thử (CLI, UI, MCP); file lỗi | Ra PDF; lỗi báo đúng dòng | - |
| R01 | Bố cục | `repo init`, `repo check --strict` | Không ghi đè file có sẵn | - |
| Y01 | Sync | Sửa local → Overleaf, sửa Overleaf → local, có tiếng Việt | Hai phía khớp sau khi tải lại | - |
| Y02 | Sync | Sửa cùng một dòng hai phía | Dừng, không mất nội dung | - |
| Y03 | Sync | File mới trong thư mục mới, file xóa, `others/`, file Git ignore | Đúng luật sync | - |
| G01 | GitHub | Commit và push repo thử | Lên GitHub đúng | - |
| N01 | NotebookLM | Nguồn, hỏi đáp trên notebook thử | Trả lời thật | - |
| W01 | Web IDE | Đủ 7 tab và mọi mục Settings, sửa file, PDF, terminal | Không lỗi console, thao tác được | - |
| M01 | Agent | `claude mcp add leafgit -- lgit mcp`, phiên Claude CLI thật đọc/sửa/compile/check | Tool chạy đúng | - |
| M02 | Agent | Claude CLI qua HTTP `/mcp?agent=` | Kết nối và có audit log | - |
| M03 | Agent | `remote init-hooks`, phiên Claude thật gửi sự kiện | Hiện trên tab AI Sessions | - |
| K01 | Skills | Cài, `verify_global_skills.py --live`, gỡ | Đúng | - |
| U01 | Cập nhật | Settings báo bản mới; `lgit update` | Lên bản mới, server khởi động lại, dữ liệu còn | - |
| X01 | Gỡ cài | Làm đúng mục Uninstall trong README rồi cài lại | Gỡ sạch gói; repo và đăng nhập `gh` còn | - |

## Lỗi

| Mã | Ca | Mức | Mô tả và cách tái hiện | Sửa ở | Trạng thái |
|---|---|---|---|---|---|
| | | | | | |
