# Hướng dẫn triển khai NetWatch AI từng bước

Tài liệu này hướng dẫn cài đặt, cấu hình, kiểm thử và thiết lập tự động hóa **NetWatch AI** chạy định kỳ mỗi giờ trên Windows.

---

## Bước 1: Yêu cầu hệ thống

- **Hệ điều hành:** Windows 10 / Windows 11
- **Python:** Phiên bản 3.11 trở lên (đã kiểm tra tốt trên Python 3.13)
- **Tài khoản / API:**
  - `GEMINI_API_KEY` miễn phí từ [Google AI Studio](https://aistudio.google.com/apikey) (hoặc `ANTHROPIC_API_KEY` từ [Anthropic Console](https://console.anthropic.com/)) để chạy **Agent 1 (Nhà phân tích)** và **Agent 2 (Người báo cáo)**. *(Nếu chưa có API key, hệ thống vẫn hỗ trợ chế độ dự phòng cục bộ khi `ALLOW_RULE_FALLBACK=true`.)*
  - Tài khoản email SMTP (ví dụ Gmail kèm **Mật khẩu ứng dụng / App Password** 16 ký tự) để gửi email cảnh báo khi có sự cố.

---

## Bước 2: Cài đặt môi trường Python

Mở PowerShell tại thư mục gốc dự án (`D:\Project\NetWatch_AI`) và chạy:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Bước 3: Cấu hình file `.env`

1. Sao chép file mẫu `.env.example` thành `.env`:

```powershell
Copy-Item .env.example .env
```

2. Mở `.env` và điền các thông tin quan trọng:
   - `AI_PROVIDER`: Mặc định `gemini` (hoặc `auto` / `claude` / `fallback`).
   - `GEMINI_API_KEY`: API key lấy từ [Google AI Studio](https://aistudio.google.com/apikey), `GEMINI_MODEL=gemini-3.5-flash-lite`.
   - *(Tùy chọn nếu dùng Claude)* `ANTHROPIC_API_KEY` và `CLAUDE_MODEL`.
   - `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_FROM_EMAIL`, `ALERT_TO_EMAIL`:
     - Với Gmail: bật **Xác minh 2 bước (2-Step Verification)** trong Google Account → tạo **App Password** → dán chuỗi 16 ký tự vào `SMTP_PASSWORD`.
   - Điều chỉnh các ngưỡng `THRESHOLD_*` nếu muốn nhạy hơn hoặc nới lỏng hơn theo gói cước mạng của bạn.

3. Kiểm tra lại cấu hình:

```powershell
python main.py check-config
```

4. Kiểm tra gửi email thử:

```powershell
python main.py test-email
```

---

## Bước 4: Chạy thử và kiểm thử mô phỏng sự cố

### 4.1. Chạy đo mạng thực tế 1 lần

```powershell
python main.py run
```

Sau khi chạy xong:
- Lịch sử được ghi thêm vào `data/network_history.csv`.
- Báo cáo chi tiết bằng tiếng Việt được lưu vào `reports/report_YYYYMMDD_HHMMSS.md` và `reports/latest_report.md`.
- Nếu phát hiện bất thường, hệ thống tự động gửi email cảnh báo.

### 4.2. Kiểm thử tình huống mạng lỗi (không cần làm hỏng mạng thật)

```powershell
python main.py run --simulate slow --no-email
python main.py run --simulate packet_loss
```

Các chế độ mô phỏng hỗ trợ: `normal`, `slow`, `packet_loss`, `high_ping`, `down`.

### 4.3. Xem nhanh lịch sử đo trên terminal

```powershell
python main.py history --limit 10
```

---

## Bước 5: Tự động hóa mỗi giờ với Windows Task Scheduler

Chạy PowerShell tại thư mục dự án và đăng ký tác vụ tự động:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_task.ps1
```

- Tác vụ mang tên `NetWatch_AI_Hourly` sẽ được tạo trong Windows Task Scheduler, chạy ngầm mỗi **1 giờ** (`WindowStyle Hidden`), không làm bật cửa sổ terminal gây phiền.
- Chạy thử tác vụ vừa tạo ngay lập tức:

```powershell
Start-ScheduledTask -TaskName "NetWatch_AI_Hourly"
```

- Kiểm tra nhật ký chạy tự động tại: `logs/task_scheduler.log` và `logs/netwatch.log`.
- Nếu muốn gỡ bỏ tác vụ tự động:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_task.ps1
```

---

## Bước 6: Chạy bộ kiểm thử tự động (Unit & Integration Tests)

```powershell
pytest -v
```
