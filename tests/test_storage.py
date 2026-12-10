"""Kiểm thử lưu trữ CSV, baseline lịch sử và lưu file báo cáo."""

from pathlib import Path

from netwatch.models import AnalysisResult, NetworkMetrics, ReportResult
from netwatch.storage import (
    append_history_record,
    compute_history_baseline,
    read_history,
    save_report,
)


def _sample_metrics(ts: str, ping: float, dl: float) -> NetworkMetrics:
    return NetworkMetrics(
        timestamp=ts,
        ssid="Test_WiFi",
        signal_pct=80,
        ping_host="8.8.8.8",
        ping_min_ms=ping - 2,
        ping_avg_ms=ping,
        ping_max_ms=ping + 3,
        jitter_ms=2.5,
        packet_loss_pct=0.0,
        download_mbps=dl,
        upload_mbps=30.0,
        is_connected=True,
    )


def test_storage_csv_and_baseline(tmp_path: Path) -> None:
    csv_path = tmp_path / "data" / "network_history.csv"
    reports_dir = tmp_path / "reports"

    for idx, (ts, ping, dl) in enumerate(
        [
            ("2026-12-09T10:00:00+07:00", 15.0, 90.0),
            ("2026-12-09T11:00:00+07:00", 25.0, 80.0),
        ]
    ):
        m = _sample_metrics(ts, ping, dl)
        a = AnalysisResult(severity="normal", is_anomaly=False, raw_summary=f"Run {idx}")
        r = ReportResult(
            title="Báo cáo ổn định",
            summary=f"Tóm tắt {idx}",
            markdown_report="# Báo cáo\nỔn định",
            email_subject="OK",
            email_body="OK",
        )
        rpt_file = save_report(reports_dir, m, a, r)
        append_history_record(csv_path, m, a, r, rpt_file)

    rows = read_history(csv_path)
    assert len(rows) == 2
    assert rows[0]["ssid"] == "Test_WiFi"
    assert (reports_dir / "latest_report.md").exists()

    baseline = compute_history_baseline(rows, window=24)
    assert baseline["sample_count"] == 2
    assert baseline["avg_ping_ms"] == 20.0
    assert baseline["avg_download_mbps"] == 85.0
