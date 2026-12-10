# Thiết kế hai AI agent của NetWatch AI

Tài liệu này mô tả hai AI agent trong NetWatch AI (đáp ứng **Nhiệm vụ 13**): mỗi agent làm gì, nhận và trả dữ liệu gì, được điều khiển bằng prompt nào, và hai agent phối hợp với nhau ra sao.

---

## 1. Tổng quan phối hợp

```
 Bộ đo (monitor.py)
   │  NetworkMetrics: ping, jitter, mất gói, download, upload, Wi-Fi
   ▼
 ┌──────────────────────────────┐
 │ Agent 1: Nhà phân tích        │  agents/analyst.py
 │ + ngưỡng cấu hình (.env)      │
 │ + mức nền lịch sử (CSV)       │
 └──────────────┬───────────────┘
                │  AnalysisResult (JSON): mức độ, bất thường, nguyên nhân
                ▼
 ┌──────────────────────────────┐
 │ Agent 2: Người báo cáo        │  agents/reporter.py
 └──────────────┬───────────────┘
                │  ReportResult (JSON): báo cáo Markdown, khuyến nghị, email
                ▼
   Lưu báo cáo + CSV  →  Gửi email nếu mức độ ≥ ALERT_MIN_SEVERITY
```

Hai agent **chuyên môn hóa** theo kiểu dây chuyền:

- **Agent 1** chỉ lo phần kỹ thuật: số liệu có bất thường không, nghiêm trọng đến đâu, nguyên nhân có thể là gì. Agent 1 không viết cho người dùng.
- **Agent 2** không nhìn ngưỡng hay lịch sử. Agent 2 dựa vào kết luận của Agent 1 để viết lại cho người không chuyên đọc hiểu và đưa ra các bước khắc phục.

Việc điều phối nằm ở `src/netwatch/pipeline.py`, hàm `run_monitoring_cycle()`.

---

## 2. Agent 1: Nhà phân tích (`src/netwatch/agents/analyst.py`)

### Đầu vào
Một JSON gồm 3 phần:

| Trường | Nguồn | Nội dung |
|---|---|---|
| `current_metrics` | Bộ đo | Số liệu lần đo hiện tại |
| `thresholds` | `.env` (`THRESHOLD_*`) | Ngưỡng cảnh báo và nghiêm trọng cho từng chỉ số |
| `historical_baseline` | `data/network_history.csv` | Trung bình của tối đa 24 lần đo gần nhất (ưu tiên các lần bình thường) |

### Prompt hệ thống (tóm tắt)
Agent được giao vai "Nhà phân tích mạng" với 3 việc: đọc số liệu, đối chiếu với ngưỡng và lịch sử, phân loại mức độ (`normal` / `warning` / `critical`) và dự đoán nguyên nhân. Agent **bắt buộc trả về đúng một JSON object**. Nhiệt độ (temperature) đặt là 0.1 để kết quả ổn định, ít ngẫu nhiên.

### Đầu ra: `AnalysisResult`
```json
{
  "severity": "warning",
  "is_anomaly": true,
  "anomalies": ["Dao động độ trễ (Jitter) cao: 28.4 ms (ngưỡng >= 25 ms)."],
  "comparison_with_history": "Ping cao hơn 35% so với trung bình 7 lần đo trước.",
  "probable_causes": ["Kết nối Wi-Fi chập chờn hoặc nhiễu kênh."],
  "needs_alert": true,
  "confidence": 0.85,
  "raw_summary": "Mạng có dấu hiệu chập chờn, cần theo dõi."
}
```
*(Số liệu trong ví dụ chỉ minh họa định dạng.)*

### Dự phòng
Nếu chưa có API key hoặc API lỗi (và `ALLOW_RULE_FALLBACK=true`), Agent 1 chuyển sang hàm `rule_based_analyze()`: so sánh với ngưỡng và lịch sử bằng luật cố định. Kết quả vẫn đúng định dạng trên, với `analysis_source = "rule_fallback"`.

---

## 3. Agent 2: Người báo cáo (`src/netwatch/agents/reporter.py`)

### Đầu vào
```json
{
  "metrics": { "...": "số liệu đo" },
  "analysis_from_agent_1": { "...": "toàn bộ AnalysisResult của Agent 1" }
}
```

### Prompt hệ thống (tóm tắt)
Agent được giao vai "Người báo cáo" với các việc: viết báo cáo tiếng Việt thân thiện cho người không chuyên; nếu có sự cố thì đưa 2–4 bước khắc phục cụ thể (lại gần router, khởi động lại modem, chuyển sang băng tần 5 GHz...); soạn tiêu đề và nội dung email cảnh báo. Agent cũng trả về một JSON object. Temperature là 0.3 để câu chữ tự nhiên hơn.

### Đầu ra: `ReportResult`
| Trường | Dùng để |
|---|---|
| `title`, `summary` | In ra màn hình, ghi vào CSV |
| `markdown_report` | Lưu thành `reports/report_YYYYMMDD_HHMMSS.md` và `reports/latest_report.md` |
| `recommendations` | Các bước khắc phục |
| `email_subject`, `email_body` | Nội dung email cảnh báo |

### Dự phòng
Nếu API lỗi, `template_fallback_report()` tạo báo cáo theo mẫu cố định (`report_source = "template_fallback"`).

---

## 4. Mô hình AI sử dụng

Cấu hình bằng `AI_PROVIDER` trong `.env`:

| Giá trị | Ý nghĩa |
|---|---|
| `gemini` | Dùng Google Gemini (`GEMINI_MODEL`, mặc định `gemini-3.5-flash-lite`) |
| `claude` | Dùng Anthropic Claude (`CLAUDE_MODEL`, mặc định `claude-sonnet-5-5`) |
| `auto` | Có khóa Gemini thì dùng Gemini, không thì dùng Claude |
| `fallback` | Không gọi AI, chỉ dùng luật cục bộ (để thử nghiệm offline) |

Cả hai agent gọi qua cùng một hàm `call_llm_json()` trong `agents/common.py`. Hàm này gửi prompt, nhận văn bản và tách lấy JSON (bỏ qua cả khi mô hình bọc JSON trong khối ```` ```json ````).

---

## 5. Cách biết agent nào đã chạy

Mỗi lần chạy, nguồn của từng agent được ghi lại:

- Màn hình: dòng `Agent 1 : severity=... (gemini)` và `Agent 2 : ... (gemini)`
- CSV: cột `analysis_source` và `report_source`
- Cuối mỗi file báo cáo: `Nguồn phân tích` và `Nguồn báo cáo`

Giá trị `gemini` / `claude` nghĩa là AI agent thật đã xử lý. Giá trị `rule_fallback` / `template_fallback` nghĩa là đã dùng chế độ dự phòng.

---

## 6. Chạy thử riêng phần agent (không cần chờ lịch)

```powershell
# Mạng thật
python main.py run --no-email

# Giả lập sự cố để xem 2 agent xử lý tình huống xấu
python main.py run --simulate slow --no-email
python main.py run --simulate packet_loss --no-email
python main.py run --simulate down --no-email
```
