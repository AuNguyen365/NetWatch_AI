# NetWatch AI

**Hệ thống giám sát mạng tự động với hai AI agent phối hợp**

> Nhiệm vụ 13 và 14 của HKDN

## Mô tả ngắn

NetWatch AI tự động đo chất lượng mạng Wi-Fi theo lịch định sẵn (mỗi giờ). Sau mỗi lần đo, hai AI agent phối hợp phân tích số liệu: phát hiện bất thường (mạng chậm, mất gói, ping cao) rồi viết báo cáo dễ hiểu. Kết quả được lưu lại thành lịch sử và gửi cảnh báo khi có sự cố. Người dùng không cần làm gì sau khi cài đặt.

## Vấn đề giải quyết

Kiểm tra mạng thủ công tốn thời gian, dễ bỏ sót sự cố xảy ra ngoài giờ, và số liệu thô khó hiểu với người không chuyên. NetWatch AI theo dõi liên tục và diễn giải số liệu thành lời bằng AI.

## Thành phần

| Thành phần | Vai trò |
|---|---|
| **Bộ đo (Python)** | Đo ping, độ trễ, mất gói, tốc độ tải lên/xuống |
| **Agent 1: Nhà phân tích** | Đọc số liệu, so với ngưỡng và lịch sử, xác định bất thường và mức độ nghiêm trọng |
| **Agent 2: Người báo cáo** | Nhận kết quả từ Agent 1, viết báo cáo hoặc cảnh báo ngắn gọn, đề xuất cách khắc phục |
| **Automation (Task Scheduler)** | Kích hoạt toàn bộ quy trình tự động mỗi giờ |
| **Lưu trữ và thông báo** | Ghi lịch sử vào CSV, lưu báo cáo, gửi email khi có sự cố |

## Quy trình hoạt động

```
Task Scheduler (mỗi giờ)
        │
        ▼
   Đo mạng (Python)
        │
        ▼
   Agent 1: Phân tích  ──►  Agent 2: Viết báo cáo
                                   │
                                   ▼
                     Lưu CSV + báo cáo
                                   │
                                   ▼
              (nếu bất thường) Gửi email cảnh báo
```

## Công nghệ

- Python 3.11+
- API mô hình AI: **Google Gemini** (mặc định, có gói miễn phí) hoặc **Anthropic Claude** (tùy chọn); tự chuyển sang phân tích cục bộ nếu API lỗi
- Windows Task Scheduler
- CSV
- SMTP (email)

## Chạy nhanh

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # rồi điền API key và SMTP
python main.py check-config
python main.py run --no-email
powershell -ExecutionPolicy Bypass -File .\scripts\install_task.ps1   # bật chạy tự động mỗi giờ
```

## Tài liệu

- [Hướng dẫn triển khai từng bước](docs/DEPLOYMENT.md) (cài đặt, cấu hình, tự động hóa, kiểm thử)
- [Thiết kế hai AI agent](docs/AGENTS.md) (vai trò, prompt, dữ liệu chuyển giao giữa hai agent)
- [Danh sách minh chứng cần chụp](docs/MINH_CHUNG.md) (ảnh chụp để nộp bài)

## Kết quả mong đợi

- Bảng lịch sử đo mạng nhiều lần chạy liên tiếp
- Báo cáo tự động sau mỗi lần đo, bằng tiếng Việt dễ hiểu
- Email cảnh báo khi mạng gặp sự cố
- Tài liệu hướng dẫn triển khai từng bước

## Đáp ứng yêu cầu

- **Nhiệm vụ 13:** 2 AI agent (Phân tích và Báo cáo) phối hợp để thực hiện công việc giám sát mạng.
- **Nhiệm vụ 14:** automation chạy tự động, lặp lại mỗi giờ, không cần con người can thiệp.
