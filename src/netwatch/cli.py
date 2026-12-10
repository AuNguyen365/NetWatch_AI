"""Giao diện dòng lệnh (CLI) cho NetWatch AI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from netwatch.agents.common import is_usable_api_key
from netwatch.config import Settings
from netwatch.notifier import send_email_message
from netwatch.pipeline import run_monitoring_cycle, setup_logging
from netwatch.storage import read_history


def _configure_stdio_utf8() -> None:
    """Đảm bảo xuất tiếng Việt không lỗi font trên Windows console."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _cmd_run(args: argparse.Namespace, settings: Settings) -> int:
    setup_logging(settings.logs_dir, verbose=args.verbose)
    result = run_monitoring_cycle(
        settings=settings,
        simulate=args.simulate,
        send_email=not args.no_email,
    )

    m = result.metrics
    print("=" * 64)
    print(f"NETWATCH AI | {result.report.title}")
    print("=" * 64)
    print(f"Thời điểm    : {m.timestamp}")
    print(f"Kết nối      : {m.ssid} (Tín hiệu: {m.signal_pct if m.signal_pct is not None else 'N/A'}%)")
    print(f"Ping ({m.ping_host}): avg={m.ping_avg_ms} ms | jitter={m.jitter_ms} ms | mất gói={m.packet_loss_pct}%")
    print(f"Tốc độ       : Download={m.download_mbps} Mbps | Upload={m.upload_mbps} Mbps")
    print(f"Agent 1      : severity={result.analysis.severity.upper()} ({result.analysis.analysis_source})")
    print(f"Agent 2      : {result.report.summary} ({result.report.report_source})")
    print(f"Lưu CSV      : {result.csv_path}")
    print(f"Lưu báo cáo  : {result.report_path}")
    print(f"Email        : {result.email_status}")
    print("=" * 64)
    return 0


def _cmd_check_config(settings: Settings) -> int:
    gemini_ok = is_usable_api_key(settings.gemini_api_key)
    claude_ok = is_usable_api_key(settings.anthropic_api_key)
    active_provider = settings.resolve_ai_provider()
    smtp_ok = settings.smtp.is_configured

    print("=== KIỂM TRA CẤU HÌNH NETWATCH AI ===")
    print(f"- Thư mục dự án      : {settings.project_root}")
    print(f"- File CSV lịch sử   : {settings.data_csv_path}")
    print(f"- Thư mục báo cáo    : {settings.reports_dir}")
    print(f"- AI Provider ưu tiên: {settings.ai_provider} -> Đang dùng: {active_provider or 'fallback cục bộ'}")
    print(f"- Gemini API Key     : {'ĐÃ CẤU HÌNH' if gemini_ok else 'CHƯA CẤU HÌNH'} (Model: {settings.gemini_model})")
    print(f"- Anthropic API Key  : {'ĐÃ CẤU HÌNH' if claude_ok else 'CHƯA CẤU HÌNH'} (Model: {settings.claude_model})")
    print(f"- Fallback cục bộ    : {'BẬT' if settings.allow_rule_fallback else 'TẮT'}")
    print(f"- Email SMTP         : {'ĐÃ CẤU HÌNH' if smtp_ok else 'CHƯA CẤU HÌNH'} (enabled={settings.smtp.enabled})")
    if smtp_ok:
        print(f"  + Máy chủ SMTP     : {settings.smtp.host}:{settings.smtp.port} (TLS={settings.smtp.use_tls})")
        print(f"  + Người nhận       : {settings.smtp.to_email}")
    return 0


def _cmd_test_email(settings: Settings) -> int:
    if not settings.smtp.is_configured:
        print(
            "Lỗi: Chưa cấu hình đầy đủ SMTP thực tế trong file .env "
            "(hãy thay các giá trị mẫu như your_email@gmail.com, your_16_char_app_password, receiver@gmail.com)."
        )
        return 1
    try:
        send_email_message(
            settings=settings,
            subject="[NetWatch AI] Email kiểm tra kết nối SMTP",
            body_text=(
                "Xin chào,\n\n"
                "Đây là email kiểm tra từ hệ thống NetWatch AI.\n"
                "Nếu bạn nhận được email này, cấu hình gửi cảnh báo SMTP đã hoạt động chính xác.\n"
            ),
        )
        print(f"Đã gửi email kiểm tra thành công tới: {settings.smtp.to_email}")
        return 0
    except Exception as exc:
        print(f"Gửi email kiểm tra thất bại: {exc}")
        print(
            "Gợi ý: Với Gmail, hãy bật Xác minh 2 bước, dùng App Password 16 ký tự (viết liền) cho SMTP_PASSWORD, "
            "và đảm bảo SMTP_USER / ALERT_FROM_EMAIL trùng đúng địa chỉ Gmail của bạn."
        )
        return 1


def _cmd_history(args: argparse.Namespace, settings: Settings) -> int:
    rows = read_history(settings.data_csv_path, limit=args.limit)
    if not rows:
        print(f"Chưa có dữ liệu lịch sử tại: {settings.data_csv_path}")
        return 0

    print(f"=== {len(rows)} LẦN ĐO GẦN NHẤT ({settings.data_csv_path}) ===")
    for r in rows:
        print(
            f"[{r.get('timestamp')}] {r.get('severity', '').upper():8s} | "
            f"Ping={r.get('ping_avg_ms') or '-':>6s}ms | "
            f"Loss={r.get('packet_loss_pct') or '-':>4s}% | "
            f"DL={r.get('download_mbps') or '-':>6s}Mbps | "
            f"UL={r.get('upload_mbps') or '-':>5s}Mbps | "
            f"{r.get('summary', '')[:60]}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netwatch",
        description="NetWatch AI — Hệ thống giám sát mạng tự động với 2 AI Agent",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Đường dẫn tới file .env tùy chọn",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Chạy một chu kỳ đo mạng, phân tích và báo cáo")
    run_p.add_argument(
        "--simulate",
        choices=["normal", "slow", "packet_loss", "high_ping", "down"],
        default=None,
        help="Dùng dữ liệu mô phỏng để kiểm thử AI agent và cảnh báo",
    )
    run_p.add_argument(
        "--no-email",
        action="store_true",
        help="Không gửi email cảnh báo trong lần chạy này",
    )
    run_p.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Hiển thị log chi tiết ra console",
    )

    sub.add_parser("check-config", help="Kiểm tra cấu hình .env, Claude API và SMTP")
    sub.add_parser("test-email", help="Gửi email thử để xác minh cấu hình SMTP")

    hist_p = sub.add_parser("history", help="Xem nhanh lịch sử đo mạng từ CSV")
    hist_p.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Số lượng bản ghi gần nhất muốn hiển thị (mặc định: 10)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings.load(env_file=args.env_file)

    if args.command == "run":
        return _cmd_run(args, settings)
    if args.command == "check-config":
        return _cmd_check_config(settings)
    if args.command == "test-email":
        return _cmd_test_email(settings)
    if args.command == "history":
        return _cmd_history(args, settings)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
