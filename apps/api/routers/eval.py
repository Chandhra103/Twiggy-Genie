"""Eval hook: POST /api/eval/token.

Creates a FRESH user on every call (random email) with the requested
profile and returns a valid session bearer token. No auth required.
This token is exactly what the MCP server (Phase 5) will accept.
"""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from apps.api.auth import create_token, get_db, hash_password
from apps.api.models import User
from apps.api.schemas import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    user = User(
        email=f"eval-{uuid.uuid4().hex}@twiggy.local",
        # Random unusable password: eval users authenticate via token only.
        password_hash=hash_password(secrets.token_urlsafe(32)),
        address=None,
        city=payload.city,
        lat=None,  # ETA falls back to the city centroid (packages/core/eta.py)
        lng=None,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return EvalTokenResponse(token=create_token(db, user.id))
