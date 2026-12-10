"""Tiện ích dùng chung cho các AI Agent (Google Gemini, Anthropic Claude & parse JSON)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import requests
from anthropic import Anthropic

from netwatch.config import Settings, is_usable_api_key

logger = logging.getLogger(__name__)

__all__ = [
    "call_llm_json",
    "call_gemini_json",
    "create_anthropic_client",
    "extract_text_from_message",
    "is_usable_api_key",
    "parse_json_object",
]


def create_anthropic_client(api_key: str) -> Anthropic:
    """Tạo Anthropic client."""
    return Anthropic(api_key=api_key)


def extract_text_from_message(message: Any) -> str:
    """Trích xuất chuỗi văn bản từ response của Anthropic Messages API."""
    parts: list[str] = []
    for block in getattr(message, "content", []) or []:
        text = getattr(block, "text", None)
        if text is None and isinstance(block, dict):
            text = block.get("text")
        if text:
            parts.append(text)
    return "\n".join(parts).strip()


def parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON object từ output của LLM, hỗ trợ bỏ markdown code fence."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]

    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("LLM không trả về JSON object.")
    return data


def call_gemini_json(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
    timeout_sec: int = 30,
) -> dict[str, Any]:
    """Gọi Google Gemini REST API (generateContent) và parse JSON trả về."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }

    resp = requests.post(url, headers=headers, json=body, timeout=timeout_sec)
    if resp.status_code >= 400:
        raise RuntimeError(f"Gemini API HTTP {resp.status_code}: {resp.text[:300]}")

    payload = resp.json()
    candidates = payload.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini API không trả về candidates: {payload}")

    parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not raw_text:
        raise RuntimeError("Gemini API trả về nội dung rỗng.")
    return parse_json_object(raw_text)


def call_llm_json(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
    client: Any | None = None,
) -> tuple[dict[str, Any], str] | None:
    """Gọi AI provider đã cấu hình (Gemini hoặc Claude) và trả về (json_dict, provider_name).

    Trả về None nếu không có API key hợp lệ và ALLOW_RULE_FALLBACK=true.
    """
    if client is not None:
        if hasattr(client, "generate_json"):
            data = client.generate_json(
                model=settings.gemini_model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            return (data, "gemini")

        response = client.messages.create(
            model=settings.claude_model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return (parse_json_object(extract_text_from_message(response)), "claude")

    provider = settings.resolve_ai_provider()
    if provider is None:
        if settings.allow_rule_fallback:
            logger.info("Chưa cấu hình API key AI — sử dụng bộ xử lý dự phòng cục bộ.")
            return None
        raise RuntimeError(
            "Chưa cấu hình GEMINI_API_KEY hoặc ANTHROPIC_API_KEY và đã tắt ALLOW_RULE_FALLBACK."
        )

    if provider == "gemini":
        data = call_gemini_json(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return (data, "gemini")

    claude_client = create_anthropic_client(settings.anthropic_api_key)
    response = claude_client.messages.create(
        model=settings.claude_model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return (parse_json_object(extract_text_from_message(response)), "claude")
