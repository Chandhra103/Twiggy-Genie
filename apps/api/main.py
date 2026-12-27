"""Twiggy Genie Commerce API (Phase 2) + mounted MCP server.

Run from the repo root:
    uvicorn apps.api.main:app --reload --port 8000

The MCP Streamable HTTP server is mounted at /mcp inside this same app
(stateless HTTP, DB-backed bearer sessions), so the whole backend deploys
as one Vercel Python service. The standalone MCP server
(`python -m apps.mcp.server`, port 8001) keeps working unchanged.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from apps.api.models import init_db
from apps.api.routers import auth, cart, eval, restaurants
from apps.mcp.server import create_mcp_server, mcp_server


class _McpDelegate:
    """ASGI delegate for the mounted MCP app.

    The mounted app's target can be swapped by the lifespan handler when
    a session manager instance has been used up (its run() is
    once-per-instance): on lifespan re-entry a fresh MCPServer is created
    via create_mcp_server(). Lifespan scopes are completed here directly
    because the session-manager lifecycle is owned by our lifespan below,
    not by the sub-app's own lifespan.
    """

    def __init__(self):
        self.target = None

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "lifespan":
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif message["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        if self.target is None:
            response = JSONResponse(
                {"error": "MCP server is starting"}, status_code=503
            )
            await response(scope, receive, send)
            return
        await self.target(scope, receive, send)


_mcp_delegate = _McpDelegate()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # The mounted MCP app's Streamable HTTP session manager must run for
    # the lifetime of the FastAPI app (its own lifespan is not propagated
    # through the mount/CORS layers). run() is once-per-instance, so on
    # re-entry (tests, hot reloads) fall back to a fresh MCPServer.
    from apps.mcp.server import build_app as _build_mcp_app

    server = mcp_server
    _mcp_delegate.target = _build_mcp_app(mounted=True, server=server)
    try:
        manager_cm = server.session_manager.run()
        await manager_cm.__aenter__()
    except RuntimeError:
        server = create_mcp_server()
        _mcp_delegate.target = _build_mcp_app(mounted=True, server=server)
        manager_cm = server.session_manager.run()
        await manager_cm.__aenter__()
    try:
        yield
    finally:
        await manager_cm.__aexit__(None, None, None)


app = FastAPI(title="Twiggy Genie Commerce API", lifespan=lifespan)

# CORS: ALLOWED_ORIGINS env (comma-separated) in production, e.g.
# ALLOWED_ORIGINS=https://twiggy-genie-web.vercel.app
# Unset -> any localhost origin (local dev frontend on any port).
_allowed_origins = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
]
_cors_kwargs = (
    {"allow_origins": _allowed_origins}
    if _allowed_origins
    else {"allow_origin_regex": r"https?://(localhost|127\.0\.0\.1)(:\d+)?"}
)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    **_cors_kwargs,
)

app.include_router(auth.router)
app.include_router(eval.router)
app.include_router(restaurants.router)
app.include_router(cart.router)

# Mount the MCP Streamable HTTP server at /mcp inside this same FastAPI
# app (Vercel single-service deployment; the standalone server in
# apps/mcp/server.py keeps working via `python -m apps.mcp.server`).
# Stateless HTTP + DB-backed bearer sessions => safe on serverless
# instances with no in-memory state.
app.mount("/mcp", _mcp_delegate)


@app.get("/")
@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": "twiggy-commerce-api"}
