r"""Vercel deployment tests: mounted MCP in FastAPI + vercel.json structure.

Run: .\.venv\Scripts\python.exe -m pytest tests/test_vercel_mount.py -q
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import SessionLocal, User

ROOT = Path(__file__).resolve().parents[1]
CORE_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _token():
    db = SessionLocal()
    try:
        user = User(
            email=f"vercel-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet="veg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return create_token(db, user.id)
    finally:
        db.close()


def _mcp_call(client, method, params, token=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post("/mcp", json=body, headers=headers)


def test_mounted_mcp_requires_auth_and_lists_tools():
    token = _token()
    init_params = {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "vercel-test", "version": "0"},
    }
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        # No token -> 401 (also covers the /mcp -> /mcp/ mount redirect).
        r = _mcp_call(client, "initialize", init_params)
        assert r.status_code == 401

        r = _mcp_call(client, "initialize", init_params, token)
        assert r.status_code == 200, r.text[:300]

        r = _mcp_call(client, "tools/list", {}, token)
        assert r.status_code == 200, r.text[:300]
        tools = r.json()["result"]["tools"]
        names = {t["name"] for t in tools}
        assert CORE_TOOLS <= names

        # A tool call round-trips through the mounted app with user context.
        r = _mcp_call(
            client,
            "tools/call",
            {"name": "view_cart", "arguments": {}},
            token,
        )
        assert r.status_code == 200, r.text[:300]
        assert r.json()["result"]["isError"] is False


def test_vercel_entrypoint_exposes_app():
    import main as vercel_entrypoint

    assert vercel_entrypoint.app is app


def test_vercel_json_structure():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    services = config["services"]
    assert set(services) == {"web", "twiggy-api"}
    assert services["web"]["root"] == "apps/web"
    assert services["web"]["framework"] == "nextjs"
    assert services["twiggy-api"]["root"] == "."
    assert services["twiggy-api"]["entrypoint"] == "main:app"

    bindings = services["web"]["bindings"]
    by_env = {b["env"]: b for b in bindings}
    assert by_env["TWIGGY_API_URL"]["service"] == "twiggy-api"
    assert by_env["MCP_URL"]["service"] == "twiggy-api"
    assert all(b["type"] == "service" and b["format"] == "url" for b in bindings)
    # No top-level build keys in services mode.
    for key in ("functions", "installCommand", "buildCommand", "framework"):
        assert key not in config

    rewrites = config["rewrites"]
    sources = [r["source"] for r in rewrites]
    assert sources[0] == "/api/chat"  # Next routes before generic /api
    assert sources[-1] == "/(.*)"  # web catch-all last
    destinations = [r["destination"]["service"] for r in rewrites]
    assert "twiggy-api" in destinations and "web" in destinations

    # /api prefix strip transform lives on the twiggy-api service.
    transforms = services["twiggy-api"]["routes"][0]["transforms"]
    assert transforms[0]["type"] == "request.path"
    assert transforms[0]["args"] == "/$1"


def test_requirements_split():
    runtime = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "fastapi" in runtime and "mcp==2.4.1" in runtime
    assert "pytest" not in runtime.splitlines() or "pytest" in dev
    assert "pytest" in dev and "httpx2" in dev
    assert "-r requirements.txt" in dev
