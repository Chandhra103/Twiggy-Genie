r"""Deployment smoke check for a running Twiggy Genie deployment.

Checks, in order:
  1. GET  {API_URL}/health                       -> status ok
  2. POST {API_URL}/api/eval/token               -> returns a token
  3. POST {MCP_URL} initialize, no bearer token  -> 401
  4. MCP initialize + tools/list with the token  -> expected tools present

Usage:
    .\.venv\Scripts\python.exe scripts/check_deploy.py \
        --api-url https://your-api.example.com \
        --mcp-url https://your-mcp.example.com/mcp
Defaults: $API_URL / http://127.0.0.1:8000 and $MCP_URL / http://127.0.0.1:8001/mcp.
Tokens are never printed. Exit code 0 only if every check passes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import urllib.error
import urllib.request

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def http_json(method, url, body=None, token=None, timeout=20):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def check_health(api_url):
    status, data = http_json("GET", f"{api_url}/health")
    return status == 200 and data.get("status") == "ok", f"status={status} body={data}"


def check_eval_token(api_url):
    status, data = http_json(
        "POST",
        f"{api_url}/api/eval/token",
        {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    token = data.get("token") or ""
    ok = status == 200 and bool(token)
    return ok, f"status={status} token_len={len(token)}", token or None


def check_mcp_unauthenticated(mcp_url):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "check_deploy", "version": "0"},
        },
    }
    def attempt(url):
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.headers.get("Location")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get("Location") if exc.headers else None

    status, location = attempt(mcp_url)
    # Mounted MCP (inside FastAPI) redirects /mcp -> /mcp/ (307) before
    # auth runs; follow it once and require 401 at the real endpoint.
    if status in (307, 308) and location:
        target = location if location.startswith("http") else mcp_url.rstrip("/") + "/"
        status, _loc = attempt(target)
    return status == 401, f"status={status} (expected 401)"


async def check_mcp_authenticated(mcp_url, token):
    from mcp import ClientSession
    from mcp.client.streamable_http import (
        create_mcp_http_client,
        streamable_http_client,
    )

    http_client = create_mcp_http_client(
        headers={"Authorization": f"Bearer {token}"}
    )
    async with http_client:
        async with streamable_http_client(mcp_url, http_client=http_client) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
    missing = EXPECTED_TOOLS - names
    return not missing, f"tools={sorted(names)} missing={sorted(missing)}"


def main():
    parser = argparse.ArgumentParser(description="Twiggy Genie deployment check")
    parser.add_argument("--api-url", default=os.getenv("API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--mcp-url", default=os.getenv("MCP_URL", "http://127.0.0.1:8001/mcp"))
    args = parser.parse_args()
    api_url = args.api_url.rstrip("/")
    mcp_url = args.mcp_url

    results = []

    def record(name, ok, detail):
        results.append(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    try:
        ok, detail = check_health(api_url)
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    record("API /health", ok, detail)

    token = None
    try:
        ok, detail, token = check_eval_token(api_url)
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    record("POST /api/eval/token", ok, detail)

    try:
        ok, detail = check_mcp_unauthenticated(mcp_url)
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    record("MCP without token -> 401", ok, detail)

    if token:
        try:
            ok, detail = asyncio.run(check_mcp_authenticated(mcp_url, token))
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
    else:
        ok, detail = False, "no token from previous check"
    record("MCP authenticated tools/list", ok, detail)

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
