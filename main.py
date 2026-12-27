"""Vercel entrypoint for the Twiggy Genie backend service.

Exposes the combined FastAPI application (REST API + MCP server mounted
at /mcp) as ``app`` for the Vercel Python runtime. All state lives in
Postgres (sessions/tokens/orders); nothing is kept in memory between
requests, so this is safe on serverless instances.
"""

from apps.api.main import app

__all__ = ["app"]
