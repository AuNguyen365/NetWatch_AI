"""Điều phối toàn bộ quy trình NetWatch AI: Đo -> Agent 1 -> Agent 2 -> Lưu -> Cảnh báo."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from netwatch.agents.analyst import AnalystAgent
from netwatch.agents.reporter import ReporterAgent
from netwatch.config import Settings
from netwatch.models import AnalysisResult, NetworkMetrics, ReportResult
from netwatch.monitor import collect_network_metrics
from netwatch.notifier import send_alert_if_needed
from netwatch.storage import (
    append_history_record,
    compute_history_baseline,
    read_history,
    save_report,
)


@dataclass(slots=True)
class PipelineResult:
    """Kết quả đầy đủ của một chu kỳ giám sát mạng."""

    metrics: NetworkMetrics
    analysis: AnalysisResult
    report: ReportResult
    report_path: Path
    csv_path: Path
    email_sent: bool
    email_status: str


def setup_logging(logs_dir: Path, verbose: bool = False) -> None:
    """Cấu hình ghi log ra file logs/netwatch.log và console."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "netwatch.log"

    level = logging.DEBUG if verbose else logging.INFO
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Tránh gắn trùng handler khi gọi nhiều lần trong cùng process
    if root_logger.handlers:
        return

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.WARNING if not verbose else logging.DEBUG)
    stream_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(stream_handler)


def run_monitoring_cycle(
    settings: Settings,
    simulate: str | None = None,
    send_email: bool = True,
    analyst_client: Any | None = None,
    reporter_client: Any | None = None,
) -> PipelineResult:
    """Chạy một chu kỳ giám sát mạng hoàn chỉnh."""
    logger = logging.getLogger(__name__)
    logger.info("Bắt đầu chu kỳ giám sát NetWatch AI (simulate=%s).", simulate)

    # 1. Đo chất lượng mạng
    metrics = collect_network_metrics(settings, simulate=simulate)
    logger.info(
        "Kết quả đo: ping=%sms, jitter=%sms, loss=%s%%, dl=%sMbps, ul=%sMbps",
        metrics.ping_avg_ms,
        metrics.jitter_ms,
        metrics.packet_loss_pct,
        metrics.download_mbps,
        metrics.upload_mbps,
    )

    # 2. Đọc lịch sử và tính mức nền (baseline)
    history_rows = read_history(settings.data_csv_path)
    baseline = compute_history_baseline(
        history_rows, window=settings.thresholds.history_baseline_window
    )

    # 3. Agent 1: Phân tích số liệu
    analyst = AnalystAgent(settings, client=analyst_client)
    analysis = analyst.analyze(metrics, baseline)
    logger.info(
        "Agent 1 (%s): severity=%s, anomaly=%s",
        analysis.analysis_source,
        analysis.severity,
        analysis.is_anomaly,
    )

    # 4. Agent 2: Viết báo cáo tiếng Việt dễ hiểu
    reporter = ReporterAgent(settings, client=reporter_client)
    report = reporter.compose(metrics, analysis)
    logger.info("Agent 2 (%s): %s", report.report_source, report.title)

    # 5. Lưu báo cáo Markdown + ghi dòng mới vào CSV
    report_path = save_report(settings.reports_dir, metrics, analysis, report)
    append_history_record(
        settings.data_csv_path, metrics, analysis, report, report_path
    )

    # 6. Gửi email cảnh báo nếu có bất thường
    email_sent, email_status = send_alert_if_needed(
        settings=settings,
        analysis=analysis,
        report=report,
        force_disable=not send_email,
    )

    return PipelineResult(
        metrics=metrics,
        analysis=analysis,
        report=report,
        report_path=report_path,
        csv_path=settings.data_csv_path,
        email_sent=email_sent,
        email_status=email_status,
    )
