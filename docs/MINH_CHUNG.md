# Danh sách minh chứng cần chụp khi nộp bài

Lưu ảnh vào thư mục `docs/images/` rồi chèn vào tài liệu nộp.

## Nhiệm vụ 13: Hai AI agent

- [ ] `python main.py check-config`: cho thấy đã cấu hình AI provider
- [ ] `python main.py run --no-email` trên mạng thật: hai dòng `Agent 1 ... (gemini)` và `Agent 2 ... (gemini)`
- [ ] `python main.py run --simulate slow`: tình huống sự cố, Agent 1 kết luận `CRITICAL`
- [ ] Mở một file `reports/report_*.md`: báo cáo tiếng Việt do Agent 2 viết
- [ ] Đoạn code prompt của hai agent (`agents/analyst.py`, `agents/reporter.py`)

## Nhiệm vụ 14: Automation lặp lại

- [ ] Chạy `scripts/install_task.ps1`: thông báo đăng ký thành công
- [ ] Task Scheduler: tác vụ `NetWatch_AI_Hourly`, tab **Triggers** (lặp mỗi 1 giờ)
- [ ] Task Scheduler: tab **History** hoặc cột *Last Run Time* / *Last Run Result* = `0x0`
- [ ] `logs/task_scheduler.log`: nhiều cặp dòng "Bắt đầu chạy" / "Kết thúc với mã thoát: 0" cách nhau 1 giờ
- [ ] `python main.py history --limit 20`: nhiều lần đo liên tiếp, mỗi lần một giờ
- [ ] Email cảnh báo nhận được trong hộp thư (có thể dùng `--simulate slow` để tạo)

## Lưu ý

- Để có lịch sử đẹp, để máy bật và chạy task ít nhất 5–6 tiếng trước khi chụp.
- `data/*.csv`, `reports/*.md`, `logs/*.log` bị `.gitignore` bỏ qua. Nếu nộp qua git, hãy dựa vào ảnh chụp hoặc chép vài file mẫu vào `docs/`.
- Trước khi chạy thật để lấy minh chứng, có thể xóa `data/network_history.csv` để lịch sử chỉ còn các lần đo thật (không lẫn dữ liệu mô phỏng).
