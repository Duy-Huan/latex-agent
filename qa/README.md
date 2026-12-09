# QA / QC của LeafGit

Thư mục này là nguồn duy nhất về cách kiểm thử LeafGit. Một agent mới (phiên đã xóa, máy mới) chỉ cần đọc thư mục này và `CLAUDE.md` là biết phải chạy gì, chạy ở đâu, và thế nào mới được gọi là đạt.

## Đọc theo thứ tự

| File | Nội dung | Khi nào đọc |
|---|---|---|
| [STANDARD.md](STANDARD.md) | Tiêu chuẩn: các lớp kiểm, lệnh chạy từng lớp, cổng trước release, quy tắc an toàn, bẫy đã gặp | Luôn đọc trước |
| [FLOWS.md](FLOWS.md) | Danh sách luồng người dùng (F01…) và nhóm nhánh (I02…X01) phải kiểm, gồm cả đường lỗi | Khi lập kế hoạch kiểm tay hoặc thêm ca |
| [TEST_MATRIX.md](TEST_MATRIX.md) | Danh sách từng ca CLI, HTTP/MCP, Playwright. **Sinh tự động**, không sửa tay | Khi cần biết ca nào đã có |
| [RUNS.md](RUNS.md) | Lịch sử các lần chạy theo ngày và theo bản, gồm kết quả trên bản cài | Khi cần biết lần trước kiểm gì, còn thiếu gì |
| [BUGS.md](BUGS.md) | Lỗi đã tìm thấy (Q01…), mức độ, trạng thái, lỗi còn mở | Khi gặp lỗi: kiểm đã có chưa; khi ghi lỗi mới |

Mã nguồn của bộ kiểm thử: `tests/` (pytest), `tests/qa/` (ma trận CLI + API/MCP + Playwright), `tests/evals/` (agent eval), `tests/e2e_playwright.py` (E2E).

## Việc nhanh nhất để bắt đầu

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,e2e]" && playwright install chromium
ruff check . && ruff format --check . && mypy leafgit
pytest                                              # phải đạt 100% dòng và nhánh
python tests/qa/run_matrix.py --out matrix-report --doc qa/TEST_MATRIX.md
```

Sau khi chạy ma trận, `qa/TEST_MATRIX.md` thay đổi: commit cùng thay đổi mã.

## Quy ước ghi chép

- Mỗi lần chạy có ý nghĩa (trước release, bản phát hành, bản cài) thêm một mục vào cuối [RUNS.md](RUNS.md): ngày, bản, nơi chạy, số liệu, lỗi tìm thấy.
- Mỗi lỗi thêm một dòng vào [BUGS.md](BUGS.md) với mã `Q` kế tiếp, kèm test chặn tái phát.
- Không ghi token, cookie, mật khẩu vào bất kỳ file nào ở đây.
