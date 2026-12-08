# Plan: dùng LeafGit trên laptop, chạy trên PC ở nhà (SSH qua Tailscale hoặc ZeroTier)

Trạng thái: **chờ duyệt**, chưa viết code.

## 1. Mục tiêu

- PC ở nhà (server) và laptop (client) đều cài LeafGit.
- Trên laptop chọn làm việc với project **của laptop** hoặc **của PC**.
- Chọn project của PC thì mã nguồn, TeX Live, Git, Overleaf, NotebookLM và agent (claude, agy, codex) đều chạy trên PC. Laptop chỉ hiển thị giao diện.
- Tắt laptop, mất mạng: job trên PC vẫn chạy; mở lại thì thấy tiếp.
- Mạng chọn trong Settings: Tailscale hoặc ZeroTier.

## 2. Kiến trúc đề xuất

```
Laptop                                        PC ở nhà
trình duyệt ──> 127.0.0.1:8800 ══ SSH -L ══> 127.0.0.1:8765  LeafGit server (trong toolbox)
lgit connect          (qua Tailscale / ZeroTier)             ├─ project, TeX Live, Git, plugin
                                                             └─ tmux: claude / agy / codex / shell
```

Laptop chỉ mở một đường hầm SSH rồi hiển thị **chính giao diện của PC**. Mọi việc vì thế tự động chạy trên PC, không phải viết lại API nào, và LeafGit vẫn chỉ nghe `127.0.0.1` ở cả hai máy (không mở cổng ra mạng).

Phương án đã cân nhắc và không chọn: giao diện laptop gọi API từng phần sang PC (kiểu proxy). Phải sửa hơn 120 route và terminal, dễ lọt việc chạy nhầm trên laptop.

### Trên giao diện

- Thanh tiêu đề có bộ chọn **máy**: `Laptop này` · `PC nhà` (kiểu Orca). Chọn máy xong thì danh sách project là của máy đó.
- Đang ở PC thì header đổi màu và ghi tên máy, tránh sửa nhầm.
- **Settings → Remote**:
  - Máy này làm server (bật/tắt), kèm bảng kiểm các điều kiện ở mục 4.
  - Danh sách server đã lưu: tên, mạng, địa chỉ, user SSH, trạng thái online.
  - Mạng: **Tailscale** (tự liệt kê máy trong tailnet để chọn) hoặc **ZeroTier** (nhập IP ZeroTier; đọc danh sách cần quyền root nên không tự quét).

### Lệnh

```bash
lgit serve on|off|status           # trên PC
lgit connect add nha --tailscale home-pc     # hoặc: --zerotier 10.147.x.y
lgit connect nha                   # mở đường hầm và trình duyệt
lgit connect --list / --stop
```

(`lgit remote` đã dùng cho phiên /remote-control nên không dùng lại.)

## 3. Job không chết khi tắt laptop

| Tình huống | Hiện nay | Sau khi làm |
|---|---|---|
| Tắt laptop, job in ít | Chạy tiếp | Chạy tiếp |
| Tắt laptop, job in nhiều | **Đứng** (bộ đệm terminal đầy, đã tái hiện) | Chạy tiếp |
| Kết nối lại | Mất phần đã in | Thấy lại lịch sử |
| `lgit update` / khởi động lại server | Mất job | Job còn |

Cách làm: mỗi terminal/agent chạy trong một phiên **tmux** riêng trên PC (thêm `tmux` vào phụ thuộc RPM). Web terminal chỉ gắn vào phiên đó; SSH thẳng vào PC cũng gắn được. Phần "đứng" sẽ được sửa ngay ở bản đang làm, không chờ plan này.

PC khởi động lại thì mọi job đều mất; đó là giới hạn.

## 4. Điều kiện trên PC (server)

| Điều kiện | PC hiện tại | Xử lý |
|---|---|---|
| `sshd` trên host | đang chạy | kiểm tra và hướng dẫn |
| Tailscale / ZeroTier | cả hai đang chạy | kiểm tra |
| `loginctl enable-linger` (đăng xuất không giết job) | đã bật | kiểm tra, in lệnh nếu thiếu |
| PC không tự ngủ | chưa kiểm | cảnh báo, hướng dẫn tắt suspend |
| Server tự bật sau khi reboot | không có | tùy chọn: user unit trên host chạy `toolbox run -c ai-agents lgit up` |
| Đăng nhập SSH bằng khóa | chưa kiểm | hướng dẫn `ssh-copy-id`; LeafGit không lưu mật khẩu |

LeafGit chỉ **kiểm tra và in lệnh**, không tự sửa cấu hình SSH, tường lửa hay quyền root.

## 5. Những chỗ cần xử lý khi ở xa

| Việc | Vấn đề | Cách xử lý |
|---|---|---|
| Đăng nhập Overleaf, NotebookLM | "Sign in with Firefox" sẽ mở trên màn hình PC | Đăng nhập bằng Firefox **trên laptop**, chuyển cookie qua đường hầm SSH sang PC, kiểm tra rồi lưu trên PC; không giữ lại trên laptop |
| GitHub | Luồng mã thiết bị | Dùng được sẵn |
| Đăng nhập claude / agy / codex | Làm trong terminal trên PC | Dùng được; công cụ cần callback `localhost` thì forward thêm cổng tạm |
| Open Project (zenity) | Hộp thoại hiện trên PC | Thay bằng duyệt thư mục trên giao diện |
| Tải PDF, zip, upload | Qua trình duyệt | Dùng được sẵn |
| Đứt mạng | Đường hầm chết | Tự nối lại (`ServerAliveInterval`), giao diện báo trạng thái |
| Cổng trên laptop | Laptop đang chạy LeafGit ở 8765 | Đường hầm dùng cổng khác |
| Hai nơi cùng mở giao diện PC | "Project đang chọn" dùng chung | Giai đoạn 1: cảnh báo. Giai đoạn sau: chọn project theo từng tab |
| Cùng một bài ở cả hai máy | Dễ xung đột Overleaf | Khuyến nghị: bài đã làm trên PC thì laptop không bật auto-sync |

## 6. An toàn

- Không mở cổng nào mới: chỉ SSH. Ai SSH được vào PC mới vào được LeafGit.
- Giao diện LeafGit có terminal, nên quyền vào đường hầm tương đương quyền shell trên PC.
- Trên laptop, chương trình khác cùng user có thể gọi cổng đường hầm. Đề xuất: server sinh token mỗi lần `connect`, lấy qua SSH, bắt buộc cho mọi yêu cầu.
- Bật lại kiểm tra Host/Origin hiện có, không nới.

## 7. Giai đoạn và nghiệm thu

| GĐ | Nội dung | Đạt khi |
|---|---|---|
| 1 | tmux cho terminal và agent | Tắt trình duyệt, restart server: job vẫn chạy, gắn lại thấy lịch sử |
| 2 | `lgit serve`, `lgit connect`, token, bảng kiểm | Từ laptop mở giao diện PC, biên dịch và chạy `claude` trên PC |
| 3 | Settings → Remote, bộ chọn máy, Tailscale/ZeroTier | Chuyển qua lại giữa project laptop và PC |
| 4 | Đăng nhập từ laptop, duyệt thư mục, tự nối lại | Làm trọn một bài từ laptop mà không cần chạm PC |

Nghiệm thu thật: laptop ở mạng khác, giao một job dài cho agent, gập máy, mở lại sau và thấy job đã chạy xong.

Cần bạn hỗ trợ khi test: một laptop đã cài LeafGit và cùng tailnet / mạng ZeroTier.

## 8. Cần bạn duyệt

1. **Kiến trúc đường hầm SSH + giao diện của PC** (mục 2). Đề xuất: đồng ý.
2. **tmux** làm nền cho job (mục 3). Đề xuất: đồng ý.
3. **Đăng nhập Overleaf/NotebookLM từ laptop bằng chuyển cookie** (mục 5), hay chỉ cho đăng nhập khi ngồi tại PC? Đề xuất: chuyển cookie, làm ở giai đoạn 4.
4. **Tự bật server sau reboot** (user unit trên host). Đề xuất: tùy chọn, mặc định tắt.
5. **Phiên bản**: remote ra riêng ở 1.11.0, sau bản plugin 1.10.0. Đề xuất: đồng ý.
