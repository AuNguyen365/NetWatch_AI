"""Kiểm thử module đo mạng (monitor.py)."""

import pytest

from netwatch.monitor import parse_ping_output, simulate_metrics


def test_parse_ping_output_windows_normal() -> None:
    sample = """
Pinging 8.8.8.8 with 32 bytes of data:
Reply from 8.8.8.8: bytes=32 time=12ms TTL=117
Reply from 8.8.8.8: bytes=32 time=16ms TTL=117
Reply from 8.8.8.8: bytes=32 time<1ms TTL=117
Reply from 8.8.8.8: bytes=32 time=14ms TTL=117

Ping statistics for 8.8.8.8:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
"""
    stats = parse_ping_output(sample, expected_count=4)
    assert stats["ping_min_ms"] == 0.5
    assert stats["ping_max_ms"] == 16.0
    assert stats["ping_avg_ms"] == 10.62
    assert stats["packet_loss_pct"] == 0.0
    assert stats["jitter_ms"] is not None and stats["jitter_ms"] > 0


def test_parse_ping_output_partial_loss() -> None:
    sample = """
Reply from 8.8.8.8: bytes=32 time=20ms TTL=117
Request timed out.
Reply from 8.8.8.8: bytes=32 time=40ms TTL=117
Request timed out.

Ping statistics for 8.8.8.8:
    Packets: Sent = 4, Received = 2, Lost = 2 (50% loss),
"""
    stats = parse_ping_output(sample, expected_count=4)
    assert stats["ping_min_ms"] == 20.0
    assert stats["ping_max_ms"] == 40.0
    assert stats["ping_avg_ms"] == 30.0
    assert stats["jitter_ms"] == 20.0
    assert stats["packet_loss_pct"] == 50.0


def test_parse_ping_output_total_loss() -> None:
    sample = """
Request timed out.
Request timed out.
Packets: Sent = 2, Received = 0, Lost = 2 (100% loss),
"""
    stats = parse_ping_output(sample, expected_count=2)
    assert stats["ping_avg_ms"] is None
    assert stats["packet_loss_pct"] == 100.0


def test_simulate_metrics_presets_and_invalid() -> None:
    m_normal = simulate_metrics("normal")
    assert m_normal.is_connected is True
    assert m_normal.packet_loss_pct == 0.0

    m_down = simulate_metrics("down")
    assert m_down.is_connected is False
    assert m_down.packet_loss_pct == 100.0

    with pytest.raises(ValueError):
        simulate_metrics("invalid_mode")
