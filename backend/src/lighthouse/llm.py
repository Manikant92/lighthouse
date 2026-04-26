"""Thin OpenAI async wrapper. JSON-mode for synthesis, plain text for drafting.

Two models per the brief:
  * gpt-4o-mini for cheap calls (Slack drafting, descriptions)
  * gpt-4o      for the final investigation synthesis (JSON mode, schema-bound)
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from openai import AsyncOpenAI

from .config import get_settings


log = structlog.get_logger("llm")


class LLMClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())

    async def synth_json(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 2000,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Force JSON output via response_format. Returns the parsed dict."""
        m = model or self.settings.openai_model_smart
        resp = await self.client.chat.completions.create(
            model=m,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
            temperature=temperature,
        )
        text = resp.choices[0].message.content or "{}"
        log.info("llm_synth_json", model=m, tokens=resp.usage.total_tokens if resp.usage else None)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Fallback: best-effort find the JSON object in the response.
            i, j = text.find("{"), text.rfind("}")
            if i >= 0 and j > i:
                return json.loads(text[i : j + 1])
            raise

    async def draft_text(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 800,
        temperature: float = 0.3,
    ) -> str:
        m = model or self.settings.openai_model_cheap
        resp = await self.client.chat.completions.create(
            model=m,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        log.info("llm_draft_text", model=m, tokens=resp.usage.total_tokens if resp.usage else None)
        return (resp.choices[0].message.content or "").strip()
