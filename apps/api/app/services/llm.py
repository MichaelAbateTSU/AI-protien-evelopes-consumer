"""Minimal client for any OpenAI-compatible chat completions endpoint."""

import json
import logging
from dataclasses import dataclass

import httpx

from ..config import Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMResult:
    data: dict
    cost_usd: float


def complete_json(
    settings: Settings,
    system: str,
    payload: dict,
    *,
    max_tokens: int = 500,
    timeout: float | None = None,
    client: httpx.Client | None = None,
) -> LLMResult | None:
    """Returns None on any failure so callers always have a deterministic fallback."""
    if not settings.llm_enabled:
        return None
    owned = client is None
    client = client or httpx.Client()
    try:
        response = client.post(
            settings.llm_base_url.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(payload)},
                ],
                "response_format": {"type": "json_object"},
                "max_completion_tokens": max_tokens,
            },
            timeout=timeout or settings.llm_timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
        data = json.loads(body["choices"][0]["message"]["content"])
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        usage = body.get("usage") or {}
        cost = (
            usage.get("prompt_tokens", 0) * settings.llm_input_usd_per_million
            + usage.get("completion_tokens", 0) * settings.llm_output_usd_per_million
        ) / 1_000_000
        return LLMResult(data, cost)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
        # The exception type is enough; messages may echo request content.
        log.warning("LLM request failed: %s", type(error).__name__)
        return None
    finally:
        if owned:
            client.close()
