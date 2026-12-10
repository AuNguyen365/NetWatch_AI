"""Bộ gửi email cảnh báo qua SMTP khi phát hiện sự cố mạng."""

from __future__ import annotations

import html
import logging
import smtplib
from email.message import EmailMessage

from netwatch.config import Settings
from netwatch.models import AnalysisResult, ReportResult

logger = logging.getLogger(__name__)

_SEVERITY_RANK = {"normal": 0, "warning": 1, "critical": 2}


def should_send_alert(analysis: AnalysisResult, settings: Settings) -> bool:
    """Kiểm tra xem có cần gửi email cảnh báo cho lần đo này hay không."""
    if not settings.smtp.enabled:
        return False
    if not analysis.needs_alert and not analysis.is_anomaly:
        return False
    current_rank = _SEVERITY_RANK.get(analysis.severity, 0)
    min_rank = _SEVERITY_RANK.get(settings.smtp.min_severity, 1)
    return current_rank >= min_rank


def send_email_message(
    settings: Settings,
    subject: str,
    body_text: str,
) -> None:
    """Gửi email UTF-8 qua SMTP (hỗ trợ STARTTLS và SSL)."""
    smtp_cfg = settings.smtp
    if not smtp_cfg.is_configured:
        raise ValueError(
            "Chưa cấu hình đầy đủ thông tin SMTP (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, ALERT_TO_EMAIL)."
        )

    recipients = [addr.strip() for addr in smtp_cfg.to_email.split(",") if addr.strip()]
    if not recipients:
        raise ValueError("ALERT_TO_EMAIL không có địa chỉ người nhận hợp lệ.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_cfg.from_email or smtp_cfg.user
    msg["To"] = ", ".join(recipients)
    msg.set_content(body_text, subtype="plain", charset="utf-8")

    escaped = html.escape(body_text).replace("\n", "<br>\n")
    html_body = (
        "<html><body style='font-family: Segoe UI, Arial, sans-serif; line-height: 1.5; color: #222;'>"
        f"<div style='max-width: 680px; padding: 16px; border: 1px solid #e2e8f0; border-radius: 8px;'>"
        f"{escaped}"
        "</div></body></html>"
    )
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    if smtp_cfg.port == 465:
        with smtplib.SMTP_SSL(smtp_cfg.host, smtp_cfg.port, timeout=20) as server:
            server.login(smtp_cfg.user, smtp_cfg.password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_cfg.host, smtp_cfg.port, timeout=20) as server:
            server.ehlo()
            if smtp_cfg.use_tls:
                server.starttls()
                server.ehlo()
            server.login(smtp_cfg.user, smtp_cfg.password)
            server.send_message(msg)


def send_alert_if_needed(
    settings: Settings,
    analysis: AnalysisResult,
    report: ReportResult,
    force_disable: bool = False,
) -> tuple[bool, str]:
    """Gửi email cảnh báo nếu đạt ngưỡng cấu hình. Trả về (đã_gửi, thông_điệp_trạng_thái)."""
    if force_disable:
        return (False, "Đã tắt gửi email qua tham số --no-email.")
    if not should_send_alert(analysis, settings):
        return (False, "Trạng thái bình thường hoặc dưới ngưỡng cảnh báo, không gửi email.")
    if not settings.smtp.is_configured:
        msg = "Phát hiện bất thường nhưng chưa cấu hình SMTP trong .env nên bỏ qua gửi email."
        logger.warning(msg)
        return (False, msg)

    try:
        send_email_message(
            settings=settings,
            subject=report.email_subject,
            body_text=report.email_body,
        )
        msg = f"Đã gửi email cảnh báo tới {settings.smtp.to_email}."
        logger.info(msg)
        return (True, msg)
    except Exception as exc:
        msg = f"Gửi email cảnh báo thất bại: {exc}"
        logger.error(msg)
        return (False, msg)
