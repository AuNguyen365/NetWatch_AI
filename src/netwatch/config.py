"""Cấu hình trung tâm cho NetWatch AI."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    return int(value.strip())


def _parse_float(value: str | None, default: float) -> float:
    if value is None or not value.strip():
        return default
    return float(value.strip())


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    return p if p.is_absolute() else (base_dir / p).resolve()


@dataclass(slots=True)
class ThresholdConfig:
    """Ngưỡng đánh giá chất lượng mạng."""

    ping_warning_ms: float = 80.0
    ping_critical_ms: float = 150.0
    jitter_warning_ms: float = 25.0
    packet_loss_warning_pct: float = 2.0
    packet_loss_critical_pct: float = 10.0
    download_warning_mbps: float = 15.0
    download_critical_mbps: float = 5.0
    upload_warning_mbps: float = 5.0
    upload_critical_mbps: float = 1.5
    history_baseline_window: int = 24


_SMTP_PLACEHOLDERS = {
    "your_email@gmail.com",
    "your_16_char_app_password",
    "receiver@gmail.com",
    "changeme",
}


def _is_real_value(value: str) -> bool:
    cleaned = value.strip()
    return bool(cleaned) and cleaned.lower() not in _SMTP_PLACEHOLDERS


@dataclass(slots=True)
class SmtpConfig:
    """Cấu hình SMTP để gửi email cảnh báo."""

    enabled: bool = True
    host: str = "smtp.gmail.com"
    port: int = 587
    use_tls: bool = True
    user: str = ""
    password: str = ""
    from_email: str = ""
    to_email: str = ""
    min_severity: str = "warning"

    @property
    def is_configured(self) -> bool:
        return bool(
            self.host
            and self.port
            and _is_real_value(self.user)
            and _is_real_value(self.password)
            and _is_real_value(self.to_email)
        )


_API_KEY_PLACEHOLDERS = {
    "your-key",
    "your_api_key",
    "sk-ant-api03-your-key-here",
    "your-gemini-api-key-here",
    "changeme",
}


def is_usable_api_key(api_key: str) -> bool:
    """Kiểm tra API key có hợp lệ về mặt hình thức hay chưa."""
    cleaned = api_key.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    return lowered not in _API_KEY_PLACEHOLDERS and "your-key" not in lowered and "your-gemini" not in lowered


@dataclass(slots=True)
class Settings:
    """Toàn bộ cấu hình ứng dụng NetWatch AI."""

    project_root: Path
    ai_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"
    allow_rule_fallback: bool = True
    ping_host: str = "8.8.8.8"
    ping_count: int = 10
    speedtest_download_bytes: int = 10_000_000
    speedtest_upload_bytes: int = 2_000_000
    speedtest_timeout_sec: int = 20
    data_csv_path: Path = field(default_factory=lambda: Path("data/network_history.csv"))
    reports_dir: Path = field(default_factory=lambda: Path("reports"))
    logs_dir: Path = field(default_factory=lambda: Path("logs"))
    thresholds: ThresholdConfig = field(default_factory=ThresholdConfig)
    smtp: SmtpConfig = field(default_factory=SmtpConfig)

    def resolve_ai_provider(self) -> str | None:
        """Xác định nhà cung cấp AI sẽ dùng ('gemini', 'claude' hoặc None nếu dùng fallback)."""
        pref = self.ai_provider.strip().lower()
        has_gemini = is_usable_api_key(self.gemini_api_key)
        has_claude = is_usable_api_key(self.anthropic_api_key)

        if pref == "fallback":
            return None
        if pref == "gemini":
            return "gemini" if has_gemini else None
        if pref == "claude":
            return "claude" if has_claude else None
        # auto: ưu tiên Gemini nếu có, sau đó Claude
        if has_gemini:
            return "gemini"
        if has_claude:
            return "claude"
        return None

    @classmethod
    def load(cls, project_root: Path | None = None, env_file: Path | None = None) -> Settings:
        """Tải cấu hình từ file .env và biến môi trường."""
        root = (project_root or Path(__file__).resolve().parents[2]).resolve()
        target_env = env_file or (root / ".env")
        if target_env.exists():
            load_dotenv(dotenv_path=target_env, override=False)

        thresholds = ThresholdConfig(
            ping_warning_ms=_parse_float(os.getenv("THRESHOLD_PING_WARNING_MS"), 80.0),
            ping_critical_ms=_parse_float(os.getenv("THRESHOLD_PING_CRITICAL_MS"), 150.0),
            jitter_warning_ms=_parse_float(os.getenv("THRESHOLD_JITTER_WARNING_MS"), 25.0),
            packet_loss_warning_pct=_parse_float(
                os.getenv("THRESHOLD_PACKET_LOSS_WARNING_PCT"), 2.0
            ),
            packet_loss_critical_pct=_parse_float(
                os.getenv("THRESHOLD_PACKET_LOSS_CRITICAL_PCT"), 10.0
            ),
            download_warning_mbps=_parse_float(
                os.getenv("THRESHOLD_DOWNLOAD_WARNING_MBPS"), 15.0
            ),
            download_critical_mbps=_parse_float(
                os.getenv("THRESHOLD_DOWNLOAD_CRITICAL_MBPS"), 5.0
            ),
            upload_warning_mbps=_parse_float(os.getenv("THRESHOLD_UPLOAD_WARNING_MBPS"), 5.0),
            upload_critical_mbps=_parse_float(os.getenv("THRESHOLD_UPLOAD_CRITICAL_MBPS"), 1.5),
            history_baseline_window=_parse_int(os.getenv("HISTORY_BASELINE_WINDOW"), 24),
        )

        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp = SmtpConfig(
            enabled=_parse_bool(os.getenv("EMAIL_ENABLED"), True),
            host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
            port=_parse_int(os.getenv("SMTP_PORT"), 587),
            use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), True),
            user=smtp_user,
            password=os.getenv("SMTP_PASSWORD", "").strip(),
            from_email=os.getenv("ALERT_FROM_EMAIL", "").strip() or smtp_user,
            to_email=os.getenv("ALERT_TO_EMAIL", "").strip(),
            min_severity=os.getenv("ALERT_MIN_SEVERITY", "warning").strip().lower(),
        )

        return cls(
            project_root=root,
            ai_provider=os.getenv("AI_PROVIDER", "auto").strip().lower(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
            claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5").strip(),
            allow_rule_fallback=_parse_bool(os.getenv("ALLOW_RULE_FALLBACK"), True),
            ping_host=os.getenv("PING_HOST", "8.8.8.8").strip(),
            ping_count=_parse_int(os.getenv("PING_COUNT"), 10),
            speedtest_download_bytes=_parse_int(
                os.getenv("SPEEDTEST_DOWNLOAD_BYTES"), 10_000_000
            ),
            speedtest_upload_bytes=_parse_int(os.getenv("SPEEDTEST_UPLOAD_BYTES"), 2_000_000),
            speedtest_timeout_sec=_parse_int(os.getenv("SPEEDTEST_TIMEOUT_SEC"), 20),
            data_csv_path=_resolve_path(
                root, os.getenv("DATA_CSV_PATH", "data/network_history.csv")
            ),
            reports_dir=_resolve_path(root, os.getenv("REPORTS_DIR", "reports")),
            logs_dir=_resolve_path(root, os.getenv("LOGS_DIR", "logs")),
            thresholds=thresholds,
            smtp=smtp,
        )
