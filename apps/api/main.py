"""Twiggy Genie Commerce API (Phase 2).

Run from the repo root:
    uvicorn apps.api.main:app --reload --port 8000
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.models import init_db
from apps.api.routers import auth, cart, eval, restaurants


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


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


@app.get("/")
@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": "twiggy-commerce-api"}
