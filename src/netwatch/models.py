"""Các cấu trúc dữ liệu dùng chung giữa Bộ đo, Agent 1, Agent 2 và Lưu trữ."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class NetworkMetrics:
    """Kết quả một lần đo chất lượng mạng."""

    timestamp: str
    ssid: str
    signal_pct: int | None
    ping_host: str
    ping_min_ms: float | None
    ping_avg_ms: float | None
    ping_max_ms: float | None
    jitter_ms: float | None
    packet_loss_pct: float
    download_mbps: float | None
    upload_mbps: float | None
    is_connected: bool
    measurement_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AnalysisResult:
    """Kết quả phân tích từ Agent 1 (Nhà phân tích)."""

    severity: str  # "normal" | "warning" | "critical"
    is_anomaly: bool
    anomalies: list[str] = field(default_factory=list)
    comparison_with_history: str = ""
    probable_causes: list[str] = field(default_factory=list)
    needs_alert: bool = False
    confidence: float = 0.9
    analysis_source: str = "claude"
    raw_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ReportResult:
    """Báo cáo dễ hiểu được tạo bởi Agent 2 (Người báo cáo)."""

    title: str
    summary: str
    markdown_report: str
    email_subject: str
    email_body: str
    recommendations: list[str] = field(default_factory=list)
    report_source: str = "claude"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
