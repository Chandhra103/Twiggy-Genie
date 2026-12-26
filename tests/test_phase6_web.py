r"""Phase 6 tests: web app structure + agent safety gates (static checks).

The Next.js production build is verified separately (npm run build);
these tests pin the contract: streaming chat route exists, tool calls go
through MCP, place_order is gated on preview + explicit user confirmation,
and no secret is hard-coded.
Run: .\.venv\Scripts\python.exe -m pytest tests/test_phase6_web.py -q
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_web_app_files_exist():
    for rel in [
        "package.json",
        "next.config.mjs",
        "app/layout.tsx",
        "app/page.tsx",
        "app/globals.css",
        "app/api/chat/route.ts",
    ]:
        assert (WEB / rel).is_file(), rel


def test_package_scripts_and_mcp_dependency():
    pkg = json.loads(read(WEB / "package.json"))
    assert pkg["scripts"]["build"].startswith("next build")
    assert "@modelcontextprotocol/sdk" in pkg["dependencies"]


def test_ui_has_chat_trace_and_cart_panel():
    page = read(WEB / "app" / "page.tsx")
    components = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((WEB / "components").glob("*.tsx"))
    )
    assert "tool_call" in page and "tool_result" in page  # visible trace
    assert "Live cart" in components  # cart panel component
    assert "ToolTrace" in page and "CartPanel" in page
    assert "/api/chat" in page  # streaming chat endpoint
    assert "twiggy_token" in page  # bearer token stored client-side


def test_agent_route_enforces_confirmation_gates():
    route = read(WEB / "app" / "api" / "chat" / "route.ts")
    # calls the same MCP tools over Streamable HTTP with the user's token
    assert "StreamableHTTPClientTransport" in route
    assert "listTools" in route and "callTool" in route
    # never place without preview / explicit yes / extra-confirmation checks
    assert "previewConfirmationId" in route
    assert "userConfirmed" in route
    assert "lastPreviewRequiresExtra" in route
    assert "requires a valid confirmation" not in route  # server-side msg is backend's job
    # the LLM-facing prompt also states the rules
    assert "ONE clarifying question" in route
    assert "requires_extra_confirmation" in route


def test_no_hardcoded_secrets():
    combined = ""
    for path in WEB.rglob("*"):
        if path.is_file() and "node_modules" not in path.parts and ".next" not in path.parts:
            if path.suffix in {".ts", ".tsx", ".js", ".mjs", ".json", ".css"}:
                combined += path.read_text(encoding="utf-8", errors="ignore")
    # Google API keys look like AIza...; none may appear in source.
    assert not re.search(r"AIza[0-9A-Za-z_-]{20,}", combined)
    route = read(WEB / "app" / "api" / "chat" / "route.ts")
    providers_lib = read(WEB / "lib" / "llmProviders.ts")
    # key comes from the environment (provider abstraction), never hard-coded
    assert "getConfiguredProviders" in route
    assert "GEMINI_API_KEY" in providers_lib and "readEnvValue" in providers_lib


def test_env_example_documented():
    env = read(ROOT / ".env.example")
    for key in ["DATABASE_URL=", "GEMINI_API_KEY=", "MCP_URL=", "NEXT_PUBLIC_API_URL="]:
        assert key in env
