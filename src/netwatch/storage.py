"""Lưu trữ lịch sử đo mạng vào CSV, tính baseline lịch sử và lưu file báo cáo."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from netwatch.models import AnalysisResult, NetworkMetrics, ReportResult

CSV_COLUMNS = [
    "timestamp",
    "ssid",
    "signal_pct",
    "ping_host",
    "ping_min_ms",
    "ping_avg_ms",
    "ping_max_ms",
    "jitter_ms",
    "packet_loss_pct",
    "download_mbps",
    "upload_mbps",
    "is_connected",
    "severity",
    "is_anomaly",
    "anomalies",
    "analysis_source",
    "report_source",
    "summary",
    "report_file",
]


def _to_float_or_none(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except ValueError:
        return None


def read_history(csv_path: Path, limit: int | None = None) -> list[dict[str, str]]:
    """Đọc các bản ghi lịch sử đo mạng từ file CSV."""
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if limit is not None and limit > 0:
        return rows[-limit:]
    return rows


def compute_history_baseline(
    rows: list[dict[str, str]], window: int = 24
) -> dict[str, Any]:
    """Tính toán giá trị trung bình lịch sử từ N lần đo gần nhất (ưu tiên các lần bình thường)."""
    if not rows:
        return {"sample_count": 0}

    recent = rows[-window:] if window > 0 else rows
    normal_rows = [r for r in recent if r.get("severity") == "normal"]
    target_rows = normal_rows if normal_rows else recent

    def avg_col(col: str) -> float | None:
        vals = [_to_float_or_none(r.get(col)) for r in target_rows]
        clean = [v for v in vals if v is not None]
        if not clean:
            return None
        return round(sum(clean) / len(clean), 2)

    return {
        "sample_count": len(target_rows),
        "total_recent_runs": len(recent),
        "avg_ping_ms": avg_col("ping_avg_ms"),
        "avg_jitter_ms": avg_col("jitter_ms"),
        "avg_packet_loss_pct": avg_col("packet_loss_pct"),
        "avg_download_mbps": avg_col("download_mbps"),
        "avg_upload_mbps": avg_col("upload_mbps"),
        "recent_anomalies_count": sum(
            1 for r in recent if str(r.get("is_anomaly", "")).lower() == "true"
        ),
    }


def save_report(
    reports_dir: Path,
    metrics: NetworkMetrics,
    analysis: AnalysisResult,
    report: ReportResult,
) -> Path:
    """Lưu báo cáo tiếng Việt ra file Markdown theo thời gian và cập nhật latest_report.md."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    dt = datetime.fromisoformat(metrics.timestamp)
    filename = f"report_{dt.strftime('%Y%m%d_%H%M%S')}.md"
    report_path = reports_dir / filename

    full_content = (
        f"{report.markdown_report.strip()}\n\n"
        f"---\n"
        f"*Thời điểm đo:* `{metrics.timestamp}` | "
        f"*Mức độ:* `{analysis.severity}` | "
        f"*Nguồn phân tích:* `{analysis.analysis_source}` | "
        f"*Nguồn báo cáo:* `{report.report_source}`\n"
    )
    report_path.write_text(full_content, encoding="utf-8")
    (reports_dir / "latest_report.md").write_text(full_content, encoding="utf-8")
    return report_path


def append_history_record(
    csv_path: Path,
    metrics: NetworkMetrics,
    analysis: AnalysisResult,
    report: ReportResult,
    report_file: Path | None,
) -> None:
    """Ghi thêm một dòng kết quả đo và phân tích vào file CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = csv_path.exists() and csv_path.stat().st_size > 0

    row = {
        "timestamp": metrics.timestamp,
        "ssid": metrics.ssid,
        "signal_pct": "" if metrics.signal_pct is None else str(metrics.signal_pct),
        "ping_host": metrics.ping_host,
        "ping_min_ms": "" if metrics.ping_min_ms is None else str(metrics.ping_min_ms),
        "ping_avg_ms": "" if metrics.ping_avg_ms is None else str(metrics.ping_avg_ms),
        "ping_max_ms": "" if metrics.ping_max_ms is None else str(metrics.ping_max_ms),
        "jitter_ms": "" if metrics.jitter_ms is None else str(metrics.jitter_ms),
        "packet_loss_pct": str(metrics.packet_loss_pct),
        "download_mbps": "" if metrics.download_mbps is None else str(metrics.download_mbps),
        "upload_mbps": "" if metrics.upload_mbps is None else str(metrics.upload_mbps),
        "is_connected": str(metrics.is_connected),
        "severity": analysis.severity,
        "is_anomaly": str(analysis.is_anomaly),
        "anomalies": "; ".join(analysis.anomalies),
        "analysis_source": analysis.analysis_source,
        "report_source": report.report_source,
        "summary": report.summary.replace("\n", " ").strip(),
        "report_file": str(report_file) if report_file else "",
    }

    with csv_path.open("a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)
