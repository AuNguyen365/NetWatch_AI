"""Bộ đo chất lượng mạng (ping, jitter, packet loss, tốc độ tải xuống/tải lên, Wi-Fi)."""

from __future__ import annotations

import logging
import platform
import re
import subprocess
import time
from datetime import datetime

import requests

from netwatch.config import Settings
from netwatch.models import NetworkMetrics

logger = logging.getLogger(__name__)

_TIME_MS_PATTERN = re.compile(r"time\s*([<=])\s*([\d.]+)\s*ms", re.IGNORECASE)
_LOSS_PCT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)%\s*(?:packet\s*)?loss", re.IGNORECASE)
_SENT_RECV_PATTERN = re.compile(
    r"(?:Sent|Packets:\s*Sent)\s*=\s*(\d+),\s*Received\s*=\s*(\d+)", re.IGNORECASE
)


def parse_ping_output(output: str, expected_count: int) -> dict[str, float | None]:
    """Phân tích đầu ra lệnh ping thành min/avg/max/jitter và tỷ lệ mất gói."""
    rtts: list[float] = []
    for op, val_str in _TIME_MS_PATTERN.findall(output):
        val = float(val_str)
        rtts.append(0.5 if op == "<" and val <= 1.0 else val)

    packet_loss: float | None = None
    sent_recv_match = _SENT_RECV_PATTERN.search(output)
    if sent_recv_match:
        sent = int(sent_recv_match.group(1))
        received = int(sent_recv_match.group(2))
        if sent > 0:
            packet_loss = round(((sent - received) / sent) * 100.0, 2)

    if packet_loss is None:
        loss_match = _LOSS_PCT_PATTERN.search(output)
        if loss_match:
            packet_loss = float(loss_match.group(1))

    if packet_loss is None:
        if expected_count > 0:
            received = min(len(rtts), expected_count)
            packet_loss = round(((expected_count - received) / expected_count) * 100.0, 2)
        else:
            packet_loss = 100.0 if not rtts else 0.0

    if not rtts:
        return {
            "ping_min_ms": None,
            "ping_avg_ms": None,
            "ping_max_ms": None,
            "jitter_ms": None,
            "packet_loss_pct": max(packet_loss, 100.0) if packet_loss is not None else 100.0,
        }

    ping_min = round(min(rtts), 2)
    ping_avg = round(sum(rtts) / len(rtts), 2)
    ping_max = round(max(rtts), 2)

    if len(rtts) >= 2:
        diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
        jitter = round(sum(diffs) / len(diffs), 2)
    else:
        jitter = 0.0

    return {
        "ping_min_ms": ping_min,
        "ping_avg_ms": ping_avg,
        "ping_max_ms": ping_max,
        "jitter_ms": jitter,
        "packet_loss_pct": packet_loss,
    }


def get_wifi_info() -> tuple[str, int | None]:
    """Lấy tên mạng Wi-Fi (SSID) và cường độ tín hiệu (%) trên Windows."""
    if platform.system().lower() != "windows":
        return ("Unknown", None)

    try:
        proc = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if proc.returncode != 0:
            return ("Ethernet / No Wi-Fi", None)

        ssid = "Ethernet / No Wi-Fi"
        signal_pct: int | None = None
        for line in proc.stdout.splitlines():
            stripped = line.strip()
            if stripped.startswith("SSID") and not stripped.startswith("SSID BSSID"):
                _, _, value = stripped.partition(":")
                cleaned = value.strip()
                if cleaned:
                    ssid = cleaned
            elif stripped.startswith("Signal"):
                _, _, value = stripped.partition(":")
                digits = re.search(r"(\d+)\s*%", value)
                if digits:
                    signal_pct = int(digits.group(1))
        return (ssid, signal_pct)
    except Exception as exc:
        logger.debug("Không thể đọc thông tin Wi-Fi: %s", exc)
        return ("Unknown", None)


def measure_ping(host: str, count: int) -> dict[str, float | None]:
    """Thực thi lệnh ping hệ thống và trả về số liệu độ trễ / mất gói."""
    is_windows = platform.system().lower() == "windows"
    cmd = ["ping", "-n" if is_windows else "-c", str(count), host]
    timeout_sec = max(15, count * 3)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        return parse_ping_output(combined, expected_count=count)
    except subprocess.TimeoutExpired:
        return {
            "ping_min_ms": None,
            "ping_avg_ms": None,
            "ping_max_ms": None,
            "jitter_ms": None,
            "packet_loss_pct": 100.0,
        }
    except Exception as exc:
        logger.warning("Lỗi khi chạy ping tới %s: %s", host, exc)
        return {
            "ping_min_ms": None,
            "ping_avg_ms": None,
            "ping_max_ms": None,
            "jitter_ms": None,
            "packet_loss_pct": 100.0,
        }


def measure_download_speed(num_bytes: int, timeout_sec: int) -> float | None:
    """Đo tốc độ tải xuống (Mbps) qua Cloudflare Speed Test endpoint."""
    url = f"https://speed.cloudflare.com/__down?bytes={num_bytes}"
    try:
        start = time.perf_counter()
        downloaded = 0
        with requests.get(url, stream=True, timeout=timeout_sec) as resp:
            resp.raise_for_status()
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    downloaded += len(chunk)
        elapsed = time.perf_counter() - start
        if elapsed <= 0 or downloaded <= 0:
            return None
        mbps = (downloaded * 8.0) / elapsed / 1_000_000.0
        return round(mbps, 2)
    except Exception as exc:
        logger.warning("Không thể đo tốc độ tải xuống: %s", exc)
        return None


def measure_upload_speed(num_bytes: int, timeout_sec: int) -> float | None:
    """Đo tốc độ tải lên (Mbps) qua Cloudflare Speed Test endpoint."""
    url = "https://speed.cloudflare.com/__up"
    payload = b"0" * num_bytes
    try:
        start = time.perf_counter()
        resp = requests.post(url, data=payload, timeout=timeout_sec)
        resp.raise_for_status()
        elapsed = time.perf_counter() - start
        if elapsed <= 0:
            return None
        mbps = (len(payload) * 8.0) / elapsed / 1_000_000.0
        return round(mbps, 2)
    except Exception as exc:
        logger.warning("Không thể đo tốc độ tải lên: %s", exc)
        return None


def simulate_metrics(mode: str, ping_host: str = "8.8.8.8") -> NetworkMetrics:
    """Sinh dữ liệu đo giả lập để kiểm thử cảnh báo và quy trình AI agent."""
    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    normalized = mode.strip().lower()

    presets: dict[str, NetworkMetrics] = {
        "normal": NetworkMetrics(
            timestamp=now_iso,
            ssid="Office_WiFi_5G (Simulated)",
            signal_pct=88,
            ping_host=ping_host,
            ping_min_ms=11.2,
            ping_avg_ms=14.8,
            ping_max_ms=19.5,
            jitter_ms=2.3,
            packet_loss_pct=0.0,
            download_mbps=95.4,
            upload_mbps=48.2,
            is_connected=True,
            measurement_notes="Dữ liệu mô phỏng trạng thái bình thường.",
        ),
        "slow": NetworkMetrics(
            timestamp=now_iso,
            ssid="Office_WiFi_5G (Simulated)",
            signal_pct=62,
            ping_host=ping_host,
            ping_min_ms=48.0,
            ping_avg_ms=92.5,
            ping_max_ms=145.0,
            jitter_ms=28.4,
            packet_loss_pct=1.0,
            download_mbps=3.2,
            upload_mbps=1.1,
            is_connected=True,
            measurement_notes="Dữ liệu mô phỏng mạng chậm nghiêm trọng.",
        ),
        "packet_loss": NetworkMetrics(
            timestamp=now_iso,
            ssid="Office_WiFi_5G (Simulated)",
            signal_pct=45,
            ping_host=ping_host,
            ping_min_ms=24.0,
            ping_avg_ms=65.3,
            ping_max_ms=210.0,
            jitter_ms=42.1,
            packet_loss_pct=15.0,
            download_mbps=12.4,
            upload_mbps=4.5,
            is_connected=True,
            measurement_notes="Dữ liệu mô phỏng mất gói cao (15%).",
        ),
        "high_ping": NetworkMetrics(
            timestamp=now_iso,
            ssid="Office_WiFi_5G (Simulated)",
            signal_pct=70,
            ping_host=ping_host,
            ping_min_ms=140.0,
            ping_avg_ms=215.6,
            ping_max_ms=340.0,
            jitter_ms=54.0,
            packet_loss_pct=3.0,
            download_mbps=28.0,
            upload_mbps=12.0,
            is_connected=True,
            measurement_notes="Dữ liệu mô phỏng ping và jitter tăng vọt.",
        ),
        "down": NetworkMetrics(
            timestamp=now_iso,
            ssid="Office_WiFi_5G (Simulated)",
            signal_pct=30,
            ping_host=ping_host,
            ping_min_ms=None,
            ping_avg_ms=None,
            ping_max_ms=None,
            jitter_ms=None,
            packet_loss_pct=100.0,
            download_mbps=None,
            upload_mbps=None,
            is_connected=False,
            measurement_notes="Dữ liệu mô phỏng mất kết nối Internet hoàn toàn.",
        ),
    }

    if normalized not in presets:
        raise ValueError(
            f"Chế độ mô phỏng không hợp lệ '{mode}'. Chọn một trong: {', '.join(presets)}"
        )
    return presets[normalized]


def collect_network_metrics(
    settings: Settings, simulate: str | None = None
) -> NetworkMetrics:
    """Thực hiện đo toàn bộ thông số mạng hoặc trả về số liệu mô phỏng."""
    if simulate:
        return simulate_metrics(simulate, ping_host=settings.ping_host)

    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    ssid, signal_pct = get_wifi_info()
    ping_stats = measure_ping(settings.ping_host, settings.ping_count)

    packet_loss = float(ping_stats["packet_loss_pct"] or 0.0)
    is_connected = packet_loss < 100.0 and ping_stats["ping_avg_ms"] is not None

    notes: list[str] = []
    if is_connected:
        download_mbps = measure_download_speed(
            settings.speedtest_download_bytes, settings.speedtest_timeout_sec
        )
        upload_mbps = measure_upload_speed(
            settings.speedtest_upload_bytes, settings.speedtest_timeout_sec
        )
        if download_mbps is None:
            notes.append("Không đo được tốc độ tải xuống.")
        if upload_mbps is None:
            notes.append("Không đo được tốc độ tải lên.")
    else:
        download_mbps = None
        upload_mbps = None
        notes.append("Mất kết nối hoặc 100% packet loss tới máy chủ kiểm tra.")

    return NetworkMetrics(
        timestamp=now_iso,
        ssid=ssid,
        signal_pct=signal_pct,
        ping_host=settings.ping_host,
        ping_min_ms=ping_stats["ping_min_ms"],
        ping_avg_ms=ping_stats["ping_avg_ms"],
        ping_max_ms=ping_stats["ping_max_ms"],
        jitter_ms=ping_stats["jitter_ms"],
        packet_loss_pct=packet_loss,
        download_mbps=download_mbps,
        upload_mbps=upload_mbps,
        is_connected=is_connected,
        measurement_notes=" ".join(notes).strip(),
    )
