r"""Part 1 tests: configurable LLM provider (web route + python mirror).

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part1_llm_provider.py -q
"""

from __future__ import annotations

import re
from pathlib import Path

from packages.evals.llm_provider import (
    describe_providers,
    get_configured_providers,
    parse_dotenv_text,
)

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"


def web_source() -> str:
    parts = []
    for base in [WEB / "app", WEB / "lib"]:
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in {".ts", ".tsx"}:
                parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_env_example_lists_all_variables():
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    for var in [
        "DATABASE_URL=",
        "LLM_PROVIDER=",
        "LLM_MODEL=",
        "GEMINI_API_KEY=",
        "GROQ_API_KEY=",
        "OPENROUTER_API_KEY=",
        "MCP_URL=",
        "NEXT_PUBLIC_API_URL=",
        "SIM_SPEED=",
    ]:
        assert var in env, var
    # secrets are empty placeholders
    for var in ["GEMINI_API_KEY=", "GROQ_API_KEY=", "OPENROUTER_API_KEY="]:
        line = [l for l in env.splitlines() if l.startswith(var)][0]
        assert line.strip() == var, line


def test_web_agent_uses_provider_abstraction():
    src = web_source()
    assert "getConfiguredProviders" in src
    assert "chat/completions" in src
    # 429 retry/backoff + fallback chain live in the provider module
    lib = (WEB / "lib" / "llmProviders.ts").read_text(encoding="utf-8")
    assert "429" in lib and "retry-after" in lib.lower()
    assert "fallback" in lib.lower()


def test_no_hardcoded_keys_in_web_source():
    src = web_source()
    assert not re.search(r"AIza[0-9A-Za-z_-]{20,}", src)  # Gemini-style keys
    assert not re.search(r"gsk_[A-Za-z0-9]{20,}", src)  # Groq-style keys
    assert not re.search(r"sk-or-v1-[0-9a-f]{20,}", src)  # OpenRouter-style keys


def test_health_endpoint_reports_provider_without_key():
    health = (WEB / "app" / "api" / "llm" / "health" / "route.ts").read_text(
        encoding="utf-8"
    )
    assert "active_provider" in health
    assert "fallback_order" in health
    # the health route must never emit key material
    assert "apiKey" not in health


def test_parse_dotenv_text():
    parsed = parse_dotenv_text(
        "# comment\nLLM_PROVIDER=groq\nGEMINI_API_KEY=\"abc123\"\nEMPTY=\n"
    )
    assert parsed["LLM_PROVIDER"] == "groq"
    assert parsed["GEMINI_API_KEY"] == "abc123"
    assert parsed["EMPTY"] == ""


def test_provider_selection_order(monkeypatch):
    monkeypatch.setattr("packages.evals.llm_provider._dotenv_values", lambda: {})
    base = {k: "" for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "LLM_PROVIDER", "LLM_MODEL")}
    monkeypatch.setattr("os.environ", {**base, "GROQ_API_KEY": "fake-groq"})
    providers = get_configured_providers()
    assert [p.id for p in providers] == ["groq"]

    env = {
        **base,
        "GEMINI_API_KEY": "fake-gemini",
        "GROQ_API_KEY": "fake-groq",
        "OPENROUTER_API_KEY": "fake-or",
        "LLM_PROVIDER": "openrouter",
        "LLM_MODEL": "some/model",
    }
    providers = get_configured_providers(env)
    assert [p.id for p in providers] == ["openrouter", "gemini", "groq"]
    assert providers[0].model == "some/model"

    assert get_configured_providers(base) == []


def test_describe_providers_never_leaks_key(monkeypatch):
    monkeypatch.setattr("packages.evals.llm_provider._dotenv_values", lambda: {})
    monkeypatch.setenv("GROQ_API_KEY", "fake-secret-value")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    info = describe_providers()
    assert info["configured"] is True and info["active_provider"] == "groq"
    assert "fake-secret-value" not in str(info)
