# Plan (bản 2): làm việc trên laptop, chạy trên PC ở nhà

Trạng thái: **đã làm xong giai đoạn 1–4**, phát hành ở **1.10.0**. Chưa làm: forward cổng callback `localhost` cho agent CLI (mục 7). Chưa nghiệm thu bằng hai máy thật.

## 1. Mục tiêu

- PC nhà và laptop **cài LeafGit giống hệt nhau**, trong toolbox `ai-agents`. PC chỉ bật thêm chế độ server.
- Quét Tailscale và ZeroTier trên máy để **chọn server**, không phải gõ địa chỉ.
- Khi chọn project, giao diện ghi rõ project nào ở **máy này**, project nào ở **server** (như Orca).
- Project của server: mã nguồn, TeX Live, Git, plugin và agent (claude, agy, codex) đều chạy trên PC. Laptop chỉ gánh giao diện.
- Tắt laptop hoặc mất mạng: job trên PC vẫn chạy.

## 2. Hai máy nối với nhau thế nào

```
LAPTOP (toolbox ai-agents)                    PC NHÀ (toolbox ai-agents)
trình duyệt                                   sshd chạy trên host
 ├─ 127.0.0.1:8765  project ở laptop          LeafGit server 127.0.0.1:8765
 └─ 127.0.0.1:8801  project ở PC ──┐           ├─ project, TeX Live, Git, plugin
        cổng trung chuyển          └─ SSH -L ─>└─ tmux: claude / agy / codex / shell
                                  (Tailscale hoặc ZeroTier)
```

- SSH vào **host** của PC; lệnh LeafGit trên PC được gọi bằng `toolbox run -c ai-agents lgit …` (tên toolbox cấu hình được). Toolbox dùng chung mạng với host nên đường hầm tới thẳng server.
- Không máy nào mở cổng ra mạng: LeafGit vẫn chỉ nghe `127.0.0.1`.
- **Mỗi server một cổng trung chuyển** trên laptop (8801, 8802…). Cổng này:
  - tự trả lời đúng một nhóm API là danh sách máy và project (`/api/hosts/…`),
  - **chuyển nguyên vẹn mọi thứ còn lại** sang PC, gồm trang web, API, WebSocket, terminal.
- Mất đường hầm thì cổng này **báo lỗi, không bao giờ làm thay trên laptop**. Nhờ vậy không có chuyện chạy nhầm máy.
- Giao diện đang chạy là của PC nên luôn khớp phiên bản API của PC. Hai máy lệch phiên bản thì cảnh báo và gợi ý `lgit update`.

## 3. Quét và chọn server

`lgit connect scan` (và nút **Quét** trong Settings → Remote):

| Mạng | Cách quét | Kết quả |
|---|---|---|
| Tailscale | `tailscale status --json` trên host, không cần root | Tên máy, hệ điều hành, địa chỉ, online/offline |
| ZeroTier | `zerotier-cli` đòi root nên không dùng. Lấy dải địa chỉ của card `zt*` rồi thử cổng 22 từng địa chỉ | Các địa chỉ có SSH; tên máy lấy được sau khi đăng nhập |

- Với mỗi máy có SSH, thử `lgit --version` bằng khóa SSH (không hỏi mật khẩu):

```
#  MẠNG       MÁY        ĐỊA CHỈ        SSH        LEAFGIT
1  tailscale  home-pc    100.x.y.z      sẵn sàng   1.10.0 (server đang chạy)
2  zerotier   (chưa rõ)  10.147.x.y     cần khóa   ?
```

- Quét ZeroTier chỉ chạy khi bạn bấm, chỉ trong mạng ZeroTier của bạn, và chỉ với dải từ /22 trở xuống (dải lớn hơn thì nhập địa chỉ tay). Mạng dùng chung với người khác thì nên cân nhắc.
- Chọn máy xong, LeafGit lưu tên, địa chỉ, user SSH, tên toolbox. Không lưu mật khẩu. Chưa có khóa thì in lệnh `ssh-copy-id`.

```bash
lgit connect scan                # quét cả hai mạng
lgit connect add nha             # chọn từ danh sách vừa quét
lgit connect nha                 # bật server trên PC nếu chưa chạy, mở đường hầm, mở trình duyệt
lgit connect list | stop nha | remove nha
lgit serve on|off|status         # trên PC
```

## 4. Giao diện chọn project

Nút tên project trên header mở bảng chọn, có ở cả hai cổng:

```
┌ Mở project ───────────────────────────── [Tìm…] ┐
│ MÁY NÀY  (laptop)                               │
│   ● paper-icml        main     sạch             │
│     thesis            draft    3 thay đổi       │
│ SERVER  home-pc · tailscale · ● online   [Ngắt] │
│     journal-q1        main     sạch             │
│     survey-hsi        main     agent đang chạy  │
│ SERVER  lab-box · zerotier · ○ offline  [Nối]   │
│     (danh sách lần trước, mờ)                   │
│ [+ Thêm server…]  [Quét mạng]                   │
└─────────────────────────────────────────────────┘
```

- Chọn project của server thì trình duyệt chuyển sang cổng của server đó; chọn project máy này thì về 8765.
- Đang ở server: header **đổi màu** và ghi `SERVER: home-pc`.
- Thêm project mới trên server bằng duyệt thư mục trong giao diện (hộp thoại zenity sẽ hiện trên màn hình PC nên không dùng).

## 5. Job không chết khi tắt laptop

- Mỗi terminal/agent chạy trong một phiên **tmux** trên PC (thêm `tmux` vào phụ thuộc RPM). Web terminal chỉ gắn vào phiên đó.
- Được: đóng laptop, đứt mạng, `lgit update`, khởi động lại server thì job vẫn chạy; gắn lại thấy lịch sử; SSH thẳng vào PC cũng gắn được.
- Không được: PC khởi động lại hoặc ngủ.
- Lỗi terminal bị đứng khi không ai kết nối đã được sửa riêng ở bản 1.10.0, không chờ plan này.

## 6. Điều kiện trên PC

| Điều kiện | PC hiện tại |
|---|---|
| `sshd` trên host | đang chạy |
| Tailscale, ZeroTier | đang chạy |
| `loginctl enable-linger` | đã bật |
| Không tự ngủ | chưa kiểm |
| Đăng nhập SSH bằng khóa | chưa kiểm |

`lgit serve status` kiểm tra và in lệnh cần chạy; LeafGit không tự sửa SSH, tường lửa hay quyền root.

## 7. Đăng nhập khi ở xa

| Dịch vụ | Cách làm |
|---|---|
| Overleaf, NotebookLM | Firefox mở **trên laptop**, cookie chuyển qua SSH sang PC, kiểm tra rồi lưu trên PC, không giữ lại ở laptop |
| GitHub | Mã thiết bị, dùng được sẵn |
| claude, agy, codex | Đăng nhập trong terminal trên PC; công cụ cần callback `localhost` thì forward thêm cổng tạm |

## 8. An toàn

- Ai SSH được vào PC mới dùng được; giao diện có terminal nên quyền đó tương đương shell.
- `lgit serve on` sinh token (file chỉ chủ máy đọc được), `connect` lấy qua SSH, cổng trung chuyển tự gắn vào yêu cầu. Chương trình khác trên PC không có token thì không gọi được.
- Cổng trung chuyển giữ kiểm tra Host/Origin như hiện nay, để trang web lạ không gọi được.

## 9. Giới hạn

- "Project đang chọn" trên server dùng chung: PC và laptop cùng mở giao diện thì đổi project ảnh hưởng nhau. Bản đầu chỉ cảnh báo.
- Cùng một bài ở cả hai máy: chỉ nên bật auto-sync Overleaf trên một máy.

## 10. Giai đoạn và nghiệm thu

| GĐ | Nội dung | Đạt khi |
|---|---|---|
| 1 | tmux cho terminal và agent | Restart server, job vẫn chạy, gắn lại thấy lịch sử |
| 2 | `lgit serve`, `lgit connect` (quét, thêm, nối), token | Từ laptop biên dịch và chạy `claude` trên PC |
| 3 | Cổng trung chuyển, bảng chọn project, Settings → Remote | Thấy và chuyển qua lại project laptop / PC |
| 4 | Đăng nhập từ laptop, duyệt thư mục, tự nối lại | Làm trọn một bài từ laptop, không chạm PC |

Nghiệm thu thật: laptop ở mạng khác, giao job dài cho agent, gập máy, mở lại thấy job đã xong. Cần một laptop đã cài LeafGit, cùng tailnet hoặc mạng ZeroTier.

## 11. Đã chốt

- Bảng chọn project chung, qua cổng trung chuyển.
- ZeroTier: quét cổng 22, kèm nhập địa chỉ tay.
- tmux.
- Chuyển cookie Firefox từ laptop sang PC khi ở chế độ server.
- Không tự bật server sau reboot.
- Phát hành chung ở 1.10.0.

## 12. Giao diện giữa các phần (để làm song song)

`leafgit/remote.py` (không phụ thuộc web):

```python
@dataclass
class Remote:
    name: str; address: str; user: str; network: str  # tailscale | zerotier | manual
    toolbox: str = "ai-agents"; port: int = 8801      # cổng trung chuyển trên laptop

class RemoteError(RuntimeError): ...

list_remotes(config_dir) -> list[Remote]
add_remote(config_dir, name, address, user, network="manual", toolbox="ai-agents") -> Remote
remove_remote(config_dir, name) -> None
scan() -> list[dict]      # network, name, address, os, online, ssh ("ready"|"needs key"|"closed"), leafgit, running
connect(config_dir, name) -> dict      # {"url": "http://127.0.0.1:8801"}
disconnect(config_dir, name) -> None
status(config_dir, name) -> dict       # connected, url, version, error
remote_projects(config_dir, name) -> list[dict]  # name, path, branch, changes, active, cached
```

Cổng trung chuyển là tiến trình riêng, `remote.connect` khởi động nó:

```
python -P -m leafgit.relay --name N --listen 8801 --upstream <cổng đầu đường hầm> \
    --token-file <file 0600> --config-dir <dir>
```

API cho giao diện (trả lời tại laptop, cả ở cổng 8765 lẫn cổng trung chuyển):

| Đường dẫn | Việc |
|---|---|
| `GET /api/hosts` | `{"here": "local" hoặc tên server, "local": {url, projects}, "remotes": [Remote + status + projects]}` |
| `POST /api/hosts/scan` | `{"found": [...]}` |
| `POST /api/hosts` `{name,address,user,network,toolbox}` | thêm |
| `POST /api/hosts/{name}/connect` / `disconnect` | nối / ngắt |
| `DELETE /api/hosts/{name}` | xóa |
| `POST`/`GET /api/hosts/{name}/login/{overleaf\|notebooklm}` | đăng nhập cho server, chạy trên laptop |
