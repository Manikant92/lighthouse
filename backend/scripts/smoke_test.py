"""Smoke test: verifies sandbox token, OpenAI key, and that both apps boot.

Run:  uv run python scripts/smoke_test.py
"""

from __future__ import annotations

import asyncio
import sys

import httpx
from openai import AsyncOpenAI

from lighthouse.config import get_settings


async def check_om(settings) -> tuple[bool, str]:
    if not settings.has_om_token:
        return False, "OM_SANDBOX_TOKEN missing — see SETUP.md"
    headers = {"Authorization": f"Bearer {settings.om_sandbox_token.get_secret_value()}"}
    try:
        async with httpx.AsyncClient(base_url=settings.om_base_url, timeout=15.0) as c:
            r = await c.get("/system/version", headers=headers)
            r.raise_for_status()
            v = r.json()
            return True, f"OM {v.get('version','?')} ok"
    except httpx.HTTPError as exc:
        return False, f"OM unreachable: {exc!r}"


async def check_openai(settings) -> tuple[bool, str]:
    if not settings.has_openai_key:
        return False, "OPENAI_API_KEY missing — see SETUP.md"
    try:
        client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
        r = await client.chat.completions.create(
            model=settings.openai_model_cheap,
            messages=[{"role": "user", "content": "reply with the single word: ok"}],
            max_tokens=4,
        )
        text = (r.choices[0].message.content or "").strip()
        return True, f"OpenAI ok ({text!r}, {r.model})"
    except Exception as exc:  # noqa: BLE001 — surfaces the real error to console
        return False, f"OpenAI failed: {exc!r}"


async def main() -> int:
    settings = get_settings()
    om_ok, om_msg = await check_om(settings)
    oai_ok, oai_msg = await check_openai(settings)
    print(f"[ {'OK' if om_ok else 'FAIL'} ] OpenMetadata sandbox: {om_msg}")
    print(f"[ {'OK' if oai_ok else 'FAIL'} ] OpenAI:               {oai_msg}")
    return 0 if (om_ok and oai_ok) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
