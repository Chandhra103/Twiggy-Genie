"""Configurable LLM provider selection for the eval harness (Part 1).

Mirrors apps/web/lib/llmProviders.ts: the provider is chosen by env vars
(process env or the repo-root .env file):

    LLM_PROVIDER   gemini | groq | openrouter   (preferred provider first)
    LLM_MODEL      model override (else per-provider default)
    GEMINI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY

All providers are called through their OpenAI-compatible
chat-completions endpoint. Keys are never printed or included in result
metadata; `describe_providers()` is key-free by construction.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROVIDER_ORDER = ("gemini", "groq", "openrouter")
PROVIDER_DEFS = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "key_env": "GEMINI_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "key_env": "GROQ_API_KEY",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-4o-mini",
        "key_env": "OPENROUTER_API_KEY",
    },
}


@dataclass(frozen=True)
class ProviderConfig:
    id: str
    base_url: str
    api_key: str
    model: str


class ProviderError(Exception):
    def __init__(self, provider_id: str, message: str, status: int | None = None):
        super().__init__(message)
        self.provider_id = provider_id
        self.status = status


def parse_dotenv_text(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _dotenv_values() -> dict[str, str]:
    candidates = [ROOT / ".env", ROOT / "apps" / "web" / ".env"]
    for path in candidates:
        try:
            return parse_dotenv_text(path.read_text(encoding="utf-8"))
        except OSError:
            continue
    return {}


def read_env(name: str, environ: dict | None = None) -> str:
    env = os.environ if environ is None else environ
    if env.get(name):
        return env[name]
    return _dotenv_values().get(name, "")


def _build_config(provider_id: str, environ: dict | None = None) -> ProviderConfig:
    definition = PROVIDER_DEFS[provider_id]
    return ProviderConfig(
        id=provider_id,
        base_url=definition["base_url"],
        api_key=read_env(definition["key_env"], environ),
        model=read_env("LLM_MODEL", environ) or definition["default_model"],
    )


def get_configured_providers(environ: dict | None = None) -> list[ProviderConfig]:
    """Configured providers in try-order (preferred first, then defaults)."""
    preferred = read_env("LLM_PROVIDER", environ).strip().lower()
    if preferred in PROVIDER_ORDER:
        order = [preferred] + [p for p in PROVIDER_ORDER if p != preferred]
    else:
        order = list(PROVIDER_ORDER)
    return [
        cfg
        for cfg in (_build_config(p, environ) for p in order)
        if cfg.api_key
    ]


def describe_providers(environ: dict | None = None) -> dict:
    """Key-free provider status (safe to print/commit in results)."""
    configured = get_configured_providers(environ)
    active = configured[0] if configured else None
    return {
        "configured": active is not None,
        "active_provider": active.id if active else None,
        "model": active.model if active else None,
        "providers": [
            {
                "id": p,
                "configured": bool(_build_config(p, environ).api_key),
                "model": _build_config(p, environ).model,
            }
            for p in PROVIDER_ORDER
        ],
        "fallback_order": [c.id for c in configured],
    }


def chat_completion(
    cfg: ProviderConfig,
    messages: list[dict],
    tools: list[dict] | None = None,
    *,
    timeout: float = 60.0,
    max_attempts: int = 4,
) -> dict:
    """One OpenAI-compatible chat completion, retrying 429/503 with backoff.

    Returns the parsed JSON body. Raises ProviderError on HTTP/network
    failure after retries (429s are retried before giving up).
    """
    body: dict = {"model": cfg.model, "messages": messages}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg.api_key}",
    }
    if cfg.id == "openrouter":
        headers["X-Title"] = "Twiggy Genie"

    last_error: Exception | None = None
    for attempt in range(max_attempts):
        request = urllib.request.Request(
            f"{cfg.base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="ignore") if exc.fp else ""
            detail = body_text[:600]
            if exc.code in (429, 503) and attempt < max_attempts - 1:
                wait = None
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after:
                    try:
                        wait = min(float(retry_after), 65.0)
                    except (TypeError, ValueError):
                        wait = None
                if wait is None:
                    # Google error bodies carry a RetryInfo retryDelay ("32s").
                    import re

                    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"', body_text)
                    if m:
                        wait = min(float(m.group(1)) + 1.0, 65.0)
                if wait is None:
                    wait = min(2.0 * 2**attempt, 65.0)
                time.sleep(wait)
                last_error = ProviderError(cfg.id, f"HTTP {exc.code}: {detail}", exc.code)
                continue
            raise ProviderError(cfg.id, f"HTTP {exc.code}: {detail}", exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = ProviderError(cfg.id, str(exc))
            if attempt < max_attempts - 1:
                time.sleep(min(1.0 * 2**attempt, 30.0))
    raise last_error or ProviderError(cfg.id, "request failed")
