"""Agent 2: Người báo cáo — Chuyển kết quả phân tích thành báo cáo tiếng Việt dễ hiểu."""

from __future__ import annotations

import json
import logging
from typing import Any

from netwatch.agents.common import call_llm_json
from netwatch.config import Settings
from netwatch.models import AnalysisResult, NetworkMetrics, ReportResult

logger = logging.getLogger(__name__)

REPORTER_SYSTEM_PROMPT = """Bạn là Agent 2 (Người báo cáo) trong hệ thống NetWatch AI.
Nhiệm vụ của bạn:
1. Nhận kết quả phân tích kỹ thuật từ Agent 1 (Nhà phân tích) cùng số liệu đo mạng.
2. Viết báo cáo ngắn gọn, rõ ràng, thân thiện bằng tiếng Việt cho người dùng không chuyên dễ hiểu.
3. Nếu có sự cố, đưa ra 2-4 bước khắc phục cụ thể, thực tế (ví dụ: kiểm tra khoảng cách router, khởi động lại modem, chuyển băng tần 5GHz, kiểm tra thiết bị chiếm băng thông...).
4. Tạo tiêu đề và nội dung email cảnh báo ngắn gọn nếu cần gửi email.

BẮT BUỘC trả lời DUY NHẤT bằng một JSON object hợp lệ với đúng các trường sau:
{
  "title": "tiêu đề báo cáo ngắn gọn bằng tiếng Việt",
  "summary": "tóm tắt 1-2 câu dễ hiểu bằng tiếng Việt",
  "markdown_report": "nội dung báo cáo đầy đủ định dạng Markdown tiếng Việt (gồm: Tổng quan, Chỉ số đo, Nhận xét & So sánh lịch sử, Khuyến nghị)",
  "recommendations": ["danh sách các bước khuyến nghị ngắn gọn"],
  "email_subject": "tiêu đề email cảnh báo ngắn gọn (ví dụ: [NetWatch AI - CẢNH BÁO] ...)",
  "email_body": "nội dung email tiếng Việt ngắn gọn, rõ ràng kèm các bước xử lý"
}"""


def _fmt(value: float | int | None, unit: str = "") -> str:
    if value is None:
        return "Không đo được"
    return f"{value}{(' ' + unit) if unit else ''}"


def template_fallback_report(
    metrics: NetworkMetrics, analysis: AnalysisResult
) -> ReportResult:
    """Tạo báo cáo tiếng Việt theo mẫu chuẩn khi không gọi được Claude API."""
    severity_vi = {
        "normal": "BÌNH THƯỜNG",
        "warning": "CẢNH BÁO",
        "critical": "NGHIÊM TRỌNG",
    }.get(analysis.severity, analysis.severity.upper())

    status_icon = {"normal": "✅", "warning": "⚠️", "critical": "🚨"}.get(
        analysis.severity, "ℹ️"
    )

    if analysis.is_anomaly:
        title = f"{status_icon} Báo cáo NetWatch AI — Mạng có dấu hiệu bất thường ({severity_vi})"
        recommendations = [
            "Kiểm tra xem có thiết bị nào đang tải/cập nhật dung lượng lớn không.",
            "Di chuyển lại gần bộ phát Wi-Fi hoặc thử chuyển sang băng tần 5GHz.",
            "Khởi động lại modem/router Wi-Fi trong 30 giây nếu tình trạng kéo dài.",
            "Nếu vẫn chậm hoặc mất gói liên tục, liên hệ nhà mạng (ISP) để kiểm tra đường truyền.",
        ]
    else:
        title = f"{status_icon} Báo cáo NetWatch AI — Kết nối mạng ổn định"
        recommendations = [
            "Không cần thao tác gì thêm, hệ thống sẽ tiếp tục tự động theo dõi ở chu kỳ tiếp theo."
        ]

    anomalies_md = (
        "\n".join(f"- {item}" for item in analysis.anomalies)
        if analysis.anomalies
        else "- Không phát hiện bất thường nào."
    )
    causes_md = (
        "\n".join(f"- {item}" for item in analysis.probable_causes)
        if analysis.probable_causes
        else "- Đường truyền hoạt động ổn định."
    )
    recs_md = "\n".join(f"{idx}. {step}" for idx, step in enumerate(recommendations, start=1))

    markdown_report = f"""# {title}

## 1. Tổng quan
- **Trạng thái:** {severity_vi}
- **Thời điểm đo:** {metrics.timestamp}
- **Mạng Wi-Fi / Kết nối:** {metrics.ssid} ({_fmt(metrics.signal_pct, '%')})
- **Nhận định nhanh:** {analysis.raw_summary}

## 2. Số liệu đo chi tiết
| Chỉ số | Giá trị đo được |
|---|---|
| Ping trung bình (tới `{metrics.ping_host}`) | {_fmt(metrics.ping_avg_ms, 'ms')} |
| Ping thấp nhất / cao nhất | {_fmt(metrics.ping_min_ms, 'ms')} / {_fmt(metrics.ping_max_ms, 'ms')} |
| Dao động độ trễ (Jitter) | {_fmt(metrics.jitter_ms, 'ms')} |
| Tỷ lệ mất gói (Packet loss) | {metrics.packet_loss_pct}% |
| Tốc độ tải xuống (Download) | {_fmt(metrics.download_mbps, 'Mbps')} |
| Tốc độ tải lên (Upload) | {_fmt(metrics.upload_mbps, 'Mbps')} |

## 3. Phân tích & So sánh lịch sử
{analysis.comparison_with_history}

**Vấn đề phát hiện:**
{anomalies_md}

**Nguyên nhân khả dĩ:**
{causes_md}

## 4. Khuyến nghị xử lý
{recs_md}
"""

    summary = analysis.raw_summary or f"Trạng thái mạng: {severity_vi}."
    email_subject = f"[NetWatch AI - {severity_vi}] {metrics.ssid}: {summary[:70]}"
    email_body = (
        f"Xin chào,\n\n"
        f"Hệ thống giám sát mạng tự động NetWatch AI phát hiện trạng thái: {severity_vi}\n"
        f"Thời điểm đo: {metrics.timestamp}\n"
        f"Mạng kết nối: {metrics.ssid}\n\n"
        f"Số liệu chính:\n"
        f"- Ping trung bình: {_fmt(metrics.ping_avg_ms, 'ms')} | Jitter: {_fmt(metrics.jitter_ms, 'ms')}\n"
        f"- Mất gói: {metrics.packet_loss_pct}%\n"
        f"- Download: {_fmt(metrics.download_mbps, 'Mbps')} | Upload: {_fmt(metrics.upload_mbps, 'Mbps')}\n\n"
        f"Vấn đề phát hiện:\n{anomalies_md}\n\n"
        f"Đề xuất khắc phục:\n{recs_md}\n\n"
        f"--\nNetWatch AI (Tự động giám sát mỗi giờ)"
    )

    return ReportResult(
        title=title,
        summary=summary,
        markdown_report=markdown_report,
        email_subject=email_subject,
        email_body=email_body,
        recommendations=recommendations,
        report_source="template_fallback",
    )


class ReporterAgent:
    """Agent 2: Chuyển kết quả phân tích thành báo cáo và cảnh báo tiếng Việt dễ hiểu."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.settings = settings
        self._client = client

    def compose(
        self, metrics: NetworkMetrics, analysis: AnalysisResult
    ) -> ReportResult:
        """Nhận phân tích từ Agent 1 và viết báo cáo hoàn chỉnh bằng tiếng Việt."""
        payload = {
            "metrics": metrics.to_dict(),
            "analysis_from_agent_1": analysis.to_dict(),
        }
        user_prompt = (
            "Dựa trên số liệu đo và kết quả phân tích từ Agent 1 sau đây, hãy viết báo cáo tiếng Việt dễ hiểu:\n"
            f"```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
        )

        try:
            llm_result = call_llm_json(
                settings=self.settings,
                system_prompt=REPORTER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                max_tokens=1500,
                temperature=0.3,
                client=self._client,
            )
            if llm_result is None:
                return template_fallback_report(metrics, analysis)

            data, provider_name = llm_result
            return ReportResult(
                title=str(data.get("title", "Báo cáo giám sát mạng NetWatch AI")),
                summary=str(data.get("summary", analysis.raw_summary)),
                markdown_report=str(data.get("markdown_report", "")),
                recommendations=[str(x) for x in data.get("recommendations", [])],
                email_subject=str(
                    data.get("email_subject", "[NetWatch AI] Thông báo trạng thái mạng")
                ),
                email_body=str(data.get("email_body", "")),
                report_source=provider_name,
            )
        except Exception as exc:
            logger.warning("Agent 2 gọi AI API thất bại: %s", exc)
            if self.settings.allow_rule_fallback:
                return template_fallback_report(metrics, analysis)
            raise
