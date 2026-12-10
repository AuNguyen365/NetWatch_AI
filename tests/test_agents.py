"""Kiểm thử Agent 1 (Nhà phân tích) và Agent 2 (Người báo cáo)."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from netwatch.agents.analyst import AnalystAgent, rule_based_analyze
from netwatch.agents.reporter import ReporterAgent
from netwatch.config import Settings
from netwatch.monitor import simulate_metrics


class _FakeMessagesAPI:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = "```json\n" + json.dumps(self._payload, ensure_ascii=False) + "\n```"
        return SimpleNamespace(content=[SimpleNamespace(text=text)])


class _FakeAnthropicClient:
    def __init__(self, payload: dict) -> None:
        self.messages = _FakeMessagesAPI(payload)


def test_analyst_and_reporter_with_claude_mock(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    metrics = simulate_metrics("packet_loss")
    baseline = {"sample_count": 5, "avg_ping_ms": 15.0, "avg_download_mbps": 90.0}

    fake_analyst_client = _FakeAnthropicClient(
        {
            "severity": "critical",
            "is_anomaly": True,
            "anomalies": ["Mất gói 15% vượt ngưỡng nghiêm trọng."],
            "comparison_with_history": "Mất gói tăng đột biến so với mức 0% trước đó.",
            "probable_causes": ["Nhiễu sóng Wi-Fi"],
            "needs_alert": True,
            "confidence": 0.95,
            "raw_summary": "Mạng đang mất gói nghiêm trọng 15%.",
        }
    )
    analyst = AnalystAgent(settings, client=fake_analyst_client)
    analysis = analyst.analyze(metrics, baseline)

    assert analysis.analysis_source == "claude"
    assert analysis.severity == "critical"
    assert analysis.is_anomaly is True
    assert analysis.needs_alert is True
    assert len(fake_analyst_client.messages.calls) == 1

    fake_reporter_client = _FakeAnthropicClient(
        {
            "title": "Cảnh báo mất gói nghiêm trọng",
            "summary": "Wi-Fi mất 15% gói tin, có thể gây rớt cuộc gọi.",
            "markdown_report": "# Cảnh báo\nMất gói 15%.",
            "recommendations": ["Khởi động lại router", "Đứng gần modem hơn"],
            "email_subject": "[NetWatch AI - NGHIÊM TRỌNG] Mất gói 15%",
            "email_body": "Phát hiện mất gói 15%. Hãy khởi động lại router.",
        }
    )
    reporter = ReporterAgent(settings, client=fake_reporter_client)
    report = reporter.compose(metrics, analysis)

    assert report.report_source == "claude"
    assert "Cảnh báo" in report.title
    assert len(report.recommendations) == 2


def test_fallback_when_no_api_key(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.anthropic_api_key = ""
    settings.allow_rule_fallback = True

    metrics = simulate_metrics("slow")
    analyst = AnalystAgent(settings)
    analysis = analyst.analyze(metrics, {"sample_count": 3, "avg_download_mbps": 90.0})

    assert analysis.analysis_source == "rule_fallback"
    assert analysis.severity == "critical"
    assert analysis.is_anomaly is True

    reporter = ReporterAgent(settings)
    report = reporter.compose(metrics, analysis)
    assert report.report_source == "template_fallback"
    assert "Tốc độ tải xuống" in report.markdown_report


def test_no_fallback_raises_without_api_key(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.anthropic_api_key = ""
    settings.allow_rule_fallback = False

    analyst = AnalystAgent(settings)
    with pytest.raises(RuntimeError):
        analyst.analyze(simulate_metrics("normal"), {"sample_count": 0})


def test_rule_based_normal_metrics(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    analysis = rule_based_analyze(
        simulate_metrics("normal"),
        {"sample_count": 2, "avg_ping_ms": 14.0, "avg_download_mbps": 92.0},
        settings,
    )
    assert analysis.severity == "normal"
    assert analysis.is_anomaly is False
    assert analysis.needs_alert is False


def test_resolve_ai_provider(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.gemini_api_key = "AIzaSyRealDummyKey12345"
    settings.anthropic_api_key = "sk-ant-real-key-12345"

    settings.ai_provider = "auto"
    assert settings.resolve_ai_provider() == "gemini"

    settings.ai_provider = "claude"
    assert settings.resolve_ai_provider() == "claude"

    settings.ai_provider = "fallback"
    assert settings.resolve_ai_provider() is None

    settings.ai_provider = "gemini"
    settings.gemini_api_key = "your-gemini-api-key-here"
    assert settings.resolve_ai_provider() is None


def test_analyst_and_reporter_with_gemini_rest_mock(tmp_path: Path) -> None:
    settings = Settings.load(project_root=tmp_path)
    settings.ai_provider = "gemini"
    settings.gemini_api_key = "AIzaSyFakeTestKey999"
    settings.gemini_model = "gemini-2.5-flash"

    metrics = simulate_metrics("slow")
    baseline = {"sample_count": 3, "avg_ping_ms": 15.0, "avg_download_mbps": 85.0}

    analyst_resp_json = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "severity": "critical",
                                    "is_anomaly": True,
                                    "anomalies": ["Tốc độ tải xuống rất chậm (3.2 Mbps)"],
                                    "comparison_with_history": "Giảm mạnh so với 85 Mbps",
                                    "probable_causes": ["Nghẽn băng thông"],
                                    "needs_alert": True,
                                    "confidence": 0.92,
                                    "raw_summary": "Mạng chậm nghiêm trọng.",
                                },
                                ensure_ascii=False,
                            )
                        }
                    ]
                }
            }
        ]
    }
    reporter_resp_json = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "title": "Cảnh báo mạng chậm (Gemini)",
                                    "summary": "Tốc độ tải xuống giảm còn 3.2 Mbps.",
                                    "markdown_report": "# Cảnh báo\nTốc độ chậm.",
                                    "recommendations": ["Khởi động lại router"],
                                    "email_subject": "[NetWatch AI - NGHIÊM TRỌNG] Mạng chậm",
                                    "email_body": "Tốc độ tải xuống chỉ đạt 3.2 Mbps.",
                                },
                                ensure_ascii=False,
                            )
                        }
                    ]
                }
            }
        ]
    }

    mock_resp_1 = MagicMock(status_code=200)
    mock_resp_1.json.return_value = analyst_resp_json
    mock_resp_2 = MagicMock(status_code=200)
    mock_resp_2.json.return_value = reporter_resp_json

    with patch("netwatch.agents.common.requests.post", side_effect=[mock_resp_1, mock_resp_2]) as mock_post:
        analysis = AnalystAgent(settings).analyze(metrics, baseline)
        report = ReporterAgent(settings).compose(metrics, analysis)

    assert analysis.analysis_source == "gemini"
    assert analysis.severity == "critical"
    assert report.report_source == "gemini"
    assert "Gemini" in report.title
    assert mock_post.call_count == 2
    called_url = mock_post.call_args_list[0].args[0]
    assert "gemini-2.5-flash:generateContent" in called_url
    assert mock_post.call_args_list[0].kwargs["headers"]["x-goog-api-key"] == "AIzaSyFakeTestKey999"
