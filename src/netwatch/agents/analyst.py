"""Agent 1: Nhà phân tích — So sánh số liệu với ngưỡng và lịch sử để phát hiện bất thường."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from typing import Any

from netwatch.agents.common import call_llm_json
from netwatch.config import Settings
from netwatch.models import AnalysisResult, NetworkMetrics

logger = logging.getLogger(__name__)

_SEVERITY_RANK = {"normal": 0, "warning": 1, "critical": 2}

ANALYST_SYSTEM_PROMPT = """Bạn là Agent 1 (Nhà phân tích mạng) trong hệ thống NetWatch AI.
Nhiệm vụ của bạn:
1. Đọc số liệu đo mạng hiện tại (ping, jitter, packet loss, tốc độ download/upload, tín hiệu Wi-Fi).
2. Đối chiếu với ngưỡng cấu hình và mức nền lịch sử (historical baseline) nếu có.
3. Xác định bất thường (nếu có), phân loại mức độ nghiêm trọng ('normal', 'warning', 'critical'), và dự đoán nguyên nhân kỹ thuật khả dĩ.

BẮT BUỘC trả lời DUY NHẤT bằng một JSON object hợp lệ (không thêm văn bản ngoài JSON) với đúng các trường sau:
{
  "severity": "normal" | "warning" | "critical",
  "is_anomaly": true | false,
  "anomalies": ["danh sách mô tả ngắn các bất thường bằng tiếng Việt, rỗng nếu bình thường"],
  "comparison_with_history": "nhận xét ngắn gọn so với lịch sử đo trước đó bằng tiếng Việt",
  "probable_causes": ["các nguyên nhân khả dĩ bằng tiếng Việt, rỗng nếu bình thường"],
  "needs_alert": true | false,
  "confidence": 0.0 đến 1.0,
  "raw_summary": "tóm tắt phân tích 1-2 câu bằng tiếng Việt cho Agent 2"
}"""


def rule_based_analyze(
    metrics: NetworkMetrics,
    baseline: dict[str, Any],
    settings: Settings,
) -> AnalysisResult:
    """Phân tích theo luật ngưỡng + so sánh lịch sử (dùng làm fallback khi không gọi API)."""
    th = settings.thresholds
    anomalies: list[str] = []
    causes: list[str] = []
    max_severity = "normal"

    def elevate(level: str) -> None:
        nonlocal max_severity
        if _SEVERITY_RANK[level] > _SEVERITY_RANK[max_severity]:
            max_severity = level

    if not metrics.is_connected or metrics.packet_loss_pct >= 100.0:
        elevate("critical")
        anomalies.append("Mất kết nối Internet hoàn toàn (100% mất gói).")
        causes.append("Mất đường truyền từ nhà mạng, router treo hoặc Wi-Fi bị ngắt.")
    else:
        # Packet loss
        if metrics.packet_loss_pct >= th.packet_loss_critical_pct:
            elevate("critical")
            anomalies.append(
                f"Tỷ lệ mất gói rất cao: {metrics.packet_loss_pct}% (ngưỡng nghiêm trọng >= {th.packet_loss_critical_pct}%)."
            )
            causes.append("Nhiễu sóng Wi-Fi mạnh, suy hao cáp hoặc nghẽn thiết bị mạng.")
        elif metrics.packet_loss_pct >= th.packet_loss_warning_pct:
            elevate("warning")
            anomalies.append(
                f"Có hiện tượng mất gói: {metrics.packet_loss_pct}% (ngưỡng cảnh báo >= {th.packet_loss_warning_pct}%)."
            )
            causes.append("Tín hiệu Wi-Fi không ổn định hoặc có xung đột kênh phát.")

        # Ping
        if metrics.ping_avg_ms is not None:
            if metrics.ping_avg_ms >= th.ping_critical_ms:
                elevate("critical")
                anomalies.append(
                    f"Độ trễ (Ping) rất cao: {metrics.ping_avg_ms} ms (ngưỡng >= {th.ping_critical_ms} ms)."
                )
                causes.append("Đường truyền quốc tế/ISP bị nghẽn hoặc có thiết bị đang chiếm băng thông.")
            elif metrics.ping_avg_ms >= th.ping_warning_ms:
                elevate("warning")
                anomalies.append(
                    f"Độ trễ (Ping) cao hơn bình thường: {metrics.ping_avg_ms} ms (ngưỡng >= {th.ping_warning_ms} ms)."
                )
                causes.append("Mạng đang có tải nền cao hoặc khoảng cách tới router xa.")

        # Jitter
        if metrics.jitter_ms is not None and metrics.jitter_ms >= th.jitter_warning_ms:
            elevate("warning")
            anomalies.append(
                f"Dao động độ trễ (Jitter) cao: {metrics.jitter_ms} ms (ngưỡng >= {th.jitter_warning_ms} ms)."
            )
            causes.append("Kết nối Wi-Fi chập chờn gây giật lag khi họp video hoặc chơi game.")

        # Download speed
        if metrics.download_mbps is not None:
            if metrics.download_mbps <= th.download_critical_mbps:
                elevate("critical")
                anomalies.append(
                    f"Tốc độ tải xuống quá chậm: {metrics.download_mbps} Mbps (<= {th.download_critical_mbps} Mbps)."
                )
                causes.append("Băng thông bị bóp hoặc nhiều thiết bị đang tải dữ liệu lớn.")
            elif metrics.download_mbps <= th.download_warning_mbps:
                elevate("warning")
                anomalies.append(
                    f"Tốc độ tải xuống chậm: {metrics.download_mbps} Mbps (<= {th.download_warning_mbps} Mbps)."
                )
                causes.append("Tắc nghẽn băng thông Wi-Fi hoặc suy giảm tốc độ từ ISP.")

        # Upload speed
        if metrics.upload_mbps is not None:
            if metrics.upload_mbps <= th.upload_critical_mbps:
                elevate("critical")
                anomalies.append(
                    f"Tốc độ tải lên quá chậm: {metrics.upload_mbps} Mbps (<= {th.upload_critical_mbps} Mbps)."
                )
                causes.append("Đường truyền upload bị nghẽn hoặc đang sao lưu đám mây.")
            elif metrics.upload_mbps <= th.upload_warning_mbps:
                elevate("warning")
                anomalies.append(
                    f"Tốc độ tải lên thấp: {metrics.upload_mbps} Mbps (<= {th.upload_warning_mbps} Mbps)."
                )

    # So sánh với lịch sử
    sample_count = int(baseline.get("sample_count", 0) or 0)
    if sample_count == 0:
        history_msg = "Chưa có dữ liệu lịch sử trước đó để đối chiếu."
    else:
        comparisons: list[str] = []
        avg_dl = baseline.get("avg_download_mbps")
        avg_ping = baseline.get("avg_ping_ms")
        if avg_dl and metrics.download_mbps is not None and avg_dl > 0:
            ratio = (metrics.download_mbps - avg_dl) / avg_dl * 100.0
            comparisons.append(f"tải xuống {ratio:+.1f}% so với trung bình {avg_dl} Mbps")
            if ratio <= -50.0 and metrics.download_mbps < th.download_warning_mbps * 1.5:
                elevate("warning")
                anomalies.append(
                    f"Tốc độ tải xuống sụt giảm mạnh ({ratio:.1f}%) so với mức nền lịch sử ({avg_dl} Mbps)."
                )
        if avg_ping and metrics.ping_avg_ms is not None and avg_ping > 0:
            ratio_p = (metrics.ping_avg_ms - avg_ping) / avg_ping * 100.0
            comparisons.append(f"ping {ratio_p:+.1f}% so với trung bình {avg_ping} ms")
            if metrics.ping_avg_ms >= avg_ping * 2.5 and metrics.ping_avg_ms > 60:
                elevate("warning")
                anomalies.append(
                    f"Ping tăng gấp {metrics.ping_avg_ms / avg_ping:.1f} lần so với trung bình lịch sử ({avg_ping} ms)."
                )
        history_msg = (
            f"Đối chiếu {sample_count} lần đo gần nhất: " + "; ".join(comparisons) + "."
            if comparisons
            else f"Đã đối chiếu với {sample_count} mẫu lịch sử."
        )

    is_anomaly = max_severity != "normal"
    # Khử trùng lặp nguyên nhân giữ nguyên thứ tự
    unique_causes = list(dict.fromkeys(causes))
    raw_summary = (
        "Mạng hoạt động ổn định, các chỉ số nằm trong ngưỡng an toàn."
        if not is_anomaly
        else f"Phát hiện {len(anomalies)} vấn đề bất thường ở mức {max_severity.upper()}: "
        + anomalies[0]
    )

    return AnalysisResult(
        severity=max_severity,
        is_anomaly=is_anomaly,
        anomalies=anomalies,
        comparison_with_history=history_msg,
        probable_causes=unique_causes,
        needs_alert=is_anomaly,
        confidence=0.85,
        analysis_source="rule_fallback",
        raw_summary=raw_summary,
    )


class AnalystAgent:
    """Agent 1: Phân tích số liệu đo mạng bằng Gemini hoặc Claude API."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.settings = settings
        self._client = client

    def analyze(
        self, metrics: NetworkMetrics, baseline: dict[str, Any]
    ) -> AnalysisResult:
        """Phân tích số liệu đo mạng hiện tại cùng ngưỡng và lịch sử."""
        payload = {
            "current_metrics": metrics.to_dict(),
            "thresholds": asdict(self.settings.thresholds),
            "historical_baseline": baseline,
        }
        user_prompt = (
            "Hãy phân tích dữ liệu đo mạng dưới đây và trả về JSON theo đúng định dạng yêu cầu:\n"
            f"```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
        )

        try:
            llm_result = call_llm_json(
                settings=self.settings,
                system_prompt=ANALYST_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                max_tokens=900,
                temperature=0.1,
                client=self._client,
            )
            if llm_result is None:
                return rule_based_analyze(metrics, baseline, self.settings)

            data, provider_name = llm_result
            severity = str(data.get("severity", "normal")).lower().strip()
            if severity not in _SEVERITY_RANK:
                severity = "warning" if data.get("is_anomaly") else "normal"

            is_anomaly = bool(data.get("is_anomaly", severity != "normal"))
            needs_alert = bool(data.get("needs_alert", is_anomaly))

            return AnalysisResult(
                severity=severity,
                is_anomaly=is_anomaly,
                anomalies=[str(x) for x in data.get("anomalies", [])],
                comparison_with_history=str(data.get("comparison_with_history", "")),
                probable_causes=[str(x) for x in data.get("probable_causes", [])],
                needs_alert=needs_alert,
                confidence=float(data.get("confidence", 0.9)),
                analysis_source=provider_name,
                raw_summary=str(data.get("raw_summary", "")),
            )
        except Exception as exc:
            logger.warning("Agent 1 gọi AI API thất bại: %s", exc)
            if self.settings.allow_rule_fallback:
                return rule_based_analyze(metrics, baseline, self.settings)
            raise
