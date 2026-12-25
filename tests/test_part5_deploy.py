r"""Part 5 tests: deployment readiness files + CORS-from-env wiring.

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part5_deploy.py -q
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_render_blueprint_has_two_services_with_env():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "name: twiggy-api" in text and "name: twiggy-mcp" in text
    assert "uvicorn apps.api.main:app" in text
    assert "python -m apps.mcp.server" in text
    assert text.count("key: DATABASE_URL") == 2
    assert "healthCheckPath: /health" in text
    assert "sync: false" in text  # secrets set in dashboard, not committed


def test_vercel_json_valid():
    data = json.loads((ROOT / "apps" / "web" / "vercel.json").read_text(encoding="utf-8"))
    assert data["framework"] == "nextjs"
    assert "npm run build" in data["buildCommand"]


def test_cors_reads_allowed_origins_env():
    api_main = (ROOT / "apps" / "api" / "main.py").read_text(encoding="utf-8")
    assert "ALLOWED_ORIGINS" in api_main
    mcp_server = (ROOT / "apps" / "mcp" / "server.py").read_text(encoding="utf-8")
    assert "ALLOWED_ORIGINS" in mcp_server and "CORSMiddleware" in mcp_server


def test_check_deploy_script_covers_required_checks():
    script = (ROOT / "scripts" / "check_deploy.py").read_text(encoding="utf-8")
    assert "/health" in script
    assert "/api/eval/token" in script
    assert "list_tools" in script
    assert "401" in script  # unauthenticated MCP check


def test_readme_top_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    top = text.split("## Build phases")[0]
    assert "twiggy-mcp.onrender.com/mcp" in top  # MCP live placeholder
    assert "Claude Desktop" in top
    assert "Cursor" in top
    assert "MCP Inspector" in top
    assert "/api/eval/token" in top
    assert "33/41" in top  # real-LLM eval summary
