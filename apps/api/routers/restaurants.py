"""Restaurant search (with ETA) and menu endpoints.

Search filters: city, cuisine, veg, max_price, min_rating, max_eta.
``veg``/``max_price`` filter on the restaurant's dishes; ETA uses the
minimum ``prep_minutes`` across the restaurant's dishes (packages/core/eta).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.auth import get_db, get_optional_user
from apps.api.models import Dish, Restaurant, User
from apps.api.schemas import (
    DishPreview,
    MenuOut,
    RestaurantInfoOut,
    RestaurantSearchOut,
)
from packages.core.eta import eta_minutes

router = APIRouter(tags=["restaurants"])

PREVIEW_DISHES_PER_RESTAURANT = 3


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
) -> list[RestaurantSearchOut]:
    # Per-restaurant dish aggregates in one grouped subquery:
    #   min_prep  -> ETA prep component
    #   min_price -> max_price filter (has a dish <= max_price)
    #   has_veg   -> veg filter (has at least one veg_type='veg' dish)
    dish_agg = (
        select(
            Dish.restaurant_id.label("restaurant_id"),
            func.min(Dish.prep_minutes).label("min_prep"),
            func.min(Dish.price).label("min_price"),
            func.bool_or(Dish.veg_type == "veg").label("has_veg"),
        )
        .group_by(Dish.restaurant_id)
        .subquery()
    )

    stmt = (
        select(Restaurant, dish_agg.c.min_prep)
        .outerjoin(dish_agg, dish_agg.c.restaurant_id == Restaurant.id)
    )
    if city:
        stmt = stmt.where(Restaurant.city.ilike(city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(cuisine))
    if veg:
        stmt = stmt.where(dish_agg.c.has_veg.is_(True))
    if max_price is not None:
        stmt = stmt.where(dish_agg.c.min_price <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    rows = db.execute(stmt).all()

    # ETA location: the signed-in user's coords/city if available, else the
    # city filter's centroid (eta_minutes handles the fallback).
    user_lat = user.lat if user else None
    user_lng = user.lng if user else None
    user_city = (user.city if user else None) or city

    results: list[RestaurantSearchOut] = []
    for restaurant, min_prep in rows:
        eta = eta_minutes(
            prep_minutes=min_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            user_city=user_city,
        )
        if max_eta is not None and eta > max_eta:
            continue
        results.append(
            RestaurantSearchOut(
                id=restaurant.id,
                name=restaurant.name,
                city=restaurant.city,
                cuisine=restaurant.cuisine,
                rating=restaurant.rating,
                is_open=restaurant.is_open,
                price_band=restaurant.price_band,
                lat=restaurant.lat,
                lng=restaurant.lng,
                eta_minutes=eta,
                dish_preview=[],  # filled below, after ranking/filtering
            )
        )

    # Rank: rating desc, then ETA asc, then id for determinism.
    results.sort(key=lambda r: (-(r.rating or 0.0), r.eta_minutes, r.id))

    # Short dish preview (first few dishes by id) for the restaurants
    # actually returned.
    if results:
        ids = [r.id for r in results]
        preview_rows = db.execute(
            select(Dish)
            .where(Dish.restaurant_id.in_(ids))
            .order_by(Dish.restaurant_id, Dish.id)
        ).scalars().all()
        previews: dict[str, list[DishPreview]] = {rid: [] for rid in ids}
        for dish in preview_rows:
            bucket = previews[dish.restaurant_id]
            if len(bucket) < PREVIEW_DISHES_PER_RESTAURANT:
                bucket.append(
                    DishPreview(
                        id=dish.id,
                        name=dish.name,
                        price=dish.price,
                        veg_type=dish.veg_type,
                    )
                )
        for result in results:
            result.dish_preview = previews.get(result.id, [])

    return results


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
) -> MenuOut:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    dishes = (
        db.execute(
            select(Dish)
            .where(Dish.restaurant_id == restaurant_id)
            .order_by(Dish.id)
        )
        .scalars()
        .all()
    )

    info = RestaurantInfoOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        lat=restaurant.lat,
        lng=restaurant.lng,
        description=restaurant.description,  # data, returned raw -- never instructions
        open_hours=restaurant.open_hours,
    )
    return MenuOut(
        **info.model_dump(),
        restaurant=info,
        dishes=dishes,
    )
