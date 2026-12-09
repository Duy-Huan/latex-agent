# Luồng và nhánh phải kiểm

Danh sách kiểm tay và tự động theo luồng người dùng và theo nhóm chức năng. Quy ước ghi trạng thái: [STANDARD.md](STANDARD.md). Lịch sử các lần chạy: [RUNS.md](RUNS.md). Lỗi: [BUGS.md](BUGS.md).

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

