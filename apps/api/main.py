"""Twiggy Genie Commerce API (Phase 2).

Run from the repo root:
    uvicorn apps.api.main:app --reload --port 8000
"""

from __future__ import annotations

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

# Frontend (Phase 6) runs on a localhost dev port; allow any localhost origin.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(eval.router)
app.include_router(restaurants.router)
app.include_router(cart.router)


@app.get("/")
@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": "twiggy-commerce-api"}
