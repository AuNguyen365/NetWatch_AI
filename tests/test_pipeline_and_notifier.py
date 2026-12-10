"""Kiểm thử bộ gửi email SMTP và toàn bộ pipeline end-to-end."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from netwatch.config import Settings
from netwatch.models import AnalysisResult
from netwatch.notifier import should_send_alert
from netwatch.pipeline import run_monitoring_cycle
from netwatch.storage import read_history


def _fake_claude(payload: dict):
    text = json.dumps(payload, ensure_ascii=False)
    msg = SimpleNamespace(content=[SimpleNamespace(text=text)])
    return SimpleNamespace(messages=SimpleNamespace(create=MagicMock(return_value=msg)))


def test_should_send_alert_respects_severity(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.smtp.enabled = True
    settings.smtp.min_severity = "critical"

    warn = AnalysisResult(severity="warning", is_anomaly=True, needs_alert=True)
    crit = AnalysisResult(severity="critical", is_anomaly=True, needs_alert=True)
    assert should_send_alert(warn, settings) is False
    assert should_send_alert(crit, settings) is True


def test_full_pipeline_end_to_end_with_email(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.data_csv_path = tmp_path / "data" / "network_history.csv"
    settings.reports_dir = tmp_path / "reports"
    settings.logs_dir = tmp_path / "logs"
    settings.smtp.enabled = True
    settings.smtp.host = "smtp.gmail.com"
    settings.smtp.port = 587
    settings.smtp.use_tls = True
    settings.smtp.user = "sender@gmail.com"
    settings.smtp.password = "abcd1234efgh5678"
    settings.smtp.from_email = "sender@example.com"
    settings.smtp.to_email = "dest@example.com"
    settings.smtp.min_severity = "warning"

    analyst_client = _fake_claude(
        {
            "severity": "warning",
            "is_anomaly": True,
            "anomalies": ["Ping cao bất thường"],
            "comparison_with_history": "Chưa có lịch sử",
            "probable_causes": ["Tắc nghẽn băng thông"],
            "needs_alert": True,
            "confidence": 0.9,
            "raw_summary": "Ping tăng cao 215ms.",
        }
    )
    reporter_client = _fake_claude(
        {
            "title": "Cảnh báo độ trễ cao",
            "summary": "Ping tăng lên 215ms.",
            "markdown_report": "# Cảnh báo\nPing tăng cao.",
            "recommendations": ["Kiểm tra Wi-Fi"],
            "email_subject": "[NetWatch AI - CẢNH BÁO] Ping cao",
            "email_body": "Ping đạt 215ms. Vui lòng kiểm tra router.",
        }
    )

    with patch("netwatch.notifier.smtplib.SMTP") as mock_smtp:
        smtp_instance = mock_smtp.return_value.__enter__.return_value
        result = run_monitoring_cycle(
            settings=settings,
            simulate="high_ping",
            send_email=True,
            analyst_client=analyst_client,
            reporter_client=reporter_client,
        )

    assert result.email_sent is True
    assert smtp_instance.starttls.called
    assert smtp_instance.login.called
    assert smtp_instance.send_message.called
    assert result.report_path.exists()
    assert (settings.reports_dir / "latest_report.md").exists()

    rows = read_history(settings.data_csv_path)
    assert len(rows) == 1
    assert rows[0]["severity"] == "warning"
    assert rows[0]["analysis_source"] == "claude"


def test_smtp_placeholder_values_not_considered_configured(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.smtp.user = "your_email@gmail.com"
    settings.smtp.password = "your_16_char_app_password"
    settings.smtp.to_email = "receiver@gmail.com"
    assert settings.smtp.is_configured is False


def test_smtp_port_465_uses_ssl_even_if_use_tls_true(tmp_path: Path) -> None:
    from netwatch.notifier import send_email_message

    settings = Settings.load(project_root=tmp_path)
    settings.smtp.host = "smtp.gmail.com"
    settings.smtp.port = 465
    settings.smtp.use_tls = True
    settings.smtp.user = "real@gmail.com"
    settings.smtp.password = "abcdefghijklmnop"
    settings.smtp.from_email = "real@gmail.com"
    settings.smtp.to_email = "dest@gmail.com"

    with patch("netwatch.notifier.smtplib.SMTP_SSL") as mock_ssl:
        ssl_instance = mock_ssl.return_value.__enter__.return_value
        send_email_message(settings, "Test", "Body")
    assert ssl_instance.login.called
    assert ssl_instance.send_message.called

