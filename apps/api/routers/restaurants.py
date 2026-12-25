"""Restaurant search (with ETA) and menu endpoints.

Thin HTTP layer over packages/core/commerce.py -- the same service the
MCP server (Phase 5) calls, so search/menu behaviour is identical.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from apps.api.auth import get_db, get_optional_user
from apps.api.models import User
from apps.api.schemas import MenuOut, RestaurantSearchOut
from packages.core import commerce

router = APIRouter(tags=["restaurants"])


@router.get("/restaurants", response_model=list[RestaurantSearchOut])
def search_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    veg: bool | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[dict]:
    return commerce.search_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        veg=veg,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
) -> MenuOut:
    try:
        data = commerce.get_menu(db, restaurant_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    return MenuOut(**data)
