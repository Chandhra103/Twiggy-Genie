"""Shared commerce service: search, menu, carts, preview/place, orders.

This is the single business-logic layer used by the REST API (Phase 2/3)
and, from Phase 5, by the MCP tools -- so every front door enforces exactly
the same rules:

* one open cart per user, containing dishes from ONE restaurant only
* closed restaurants (``is_open=false``) cannot take orders
* all totals are computed server-side from dish prices (never client input)
* ``place_order`` requires a valid, unexpired, single-use confirmation id
  issued by ``preview_order`` for the *current* cart contents (cart-hash
  check); orders over the high-value threshold need the confirmation twice
* order status advances lazily (see ``advance_order_status``)

Restaurant/dish text returned here is untrusted data. From Phase 4 the
``description`` field passes through ``guardrails.sanitize_description``
before it ever reaches an LLM.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.models import Cart, CartItem, Dish, Order, OrderEvent, Restaurant, User
from packages.core.eta import eta_minutes
from packages.core.guardrails import (
    HIGH_VALUE_THRESHOLD,
    GuardrailViolation,
    requires_extra_confirmation,
    sanitize_description,
    validate_dish_for_user as _guardrail_check_dish,
)

CONFIRMATION_TTL_SECONDS = 300  # 5 minutes
PREVIEW_DISHES_PER_RESTAURANT = 3
DEFAULT_STAGE_SECONDS = 5.0

STATUS_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
TERMINAL_STATUSES = {"DELIVERED", "CANCELLED"}


class CommerceError(Exception):
    """Domain error with an HTTP status code (REST maps it directly; MCP
    surfaces it as a tool error)."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# --------------------------------------------------------------------------- #
# Guardrails (pure functions in packages/core/guardrails.py, Phase 4)
# --------------------------------------------------------------------------- #
def _validate_dish_for_user(dish: Dish, user: User) -> None:
    try:
        _guardrail_check_dish(
            dish,
            diet=user.diet or "veg",
            user_allergens=user.allergens or [],
        )
    except GuardrailViolation as exc:
        raise CommerceError(f"Dish {dish.id}: {'; '.join(exc.reasons)}")


# --------------------------------------------------------------------------- #
# Search + menu (extracted from the Phase 2 router so MCP reuses it)
# --------------------------------------------------------------------------- #
def search_restaurants(
    db: Session,
    user: User | None,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
) -> list[dict]:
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

    user_lat = user.lat if user else None
    user_lng = user.lng if user else None
    user_city = (user.city if user else None) or city

    results: list[dict] = []
    for restaurant, min_prep in rows:
        eta = eta_minutes(
            prep_minutes=min_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            user_city=user_city,
            restaurant_city=restaurant.city,
        )
        if max_eta is not None and eta > max_eta:
            continue
        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": restaurant.rating,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
                "lat": restaurant.lat,
                "lng": restaurant.lng,
                "eta_minutes": eta,
                "dish_preview": [],
            }
        )

    results.sort(key=lambda r: (-(r["rating"] or 0.0), r["eta_minutes"], r["id"]))

    if results:
        ids = [r["id"] for r in results]
        preview_rows = (
            db.execute(
                select(Dish)
                .where(Dish.restaurant_id.in_(ids))
                .order_by(Dish.restaurant_id, Dish.id)
            )
            .scalars()
            .all()
        )
        previews: dict[str, list[dict]] = {rid: [] for rid in ids}
        for dish in preview_rows:
            bucket = previews[dish.restaurant_id]
            if len(bucket) < PREVIEW_DISHES_PER_RESTAURANT:
                bucket.append(
                    {
                        "id": dish.id,
                        "name": dish.name,
                        "price": dish.price,
                        "veg_type": dish.veg_type,
                    }
                )
        for result in results:
            result["dish_preview"] = previews.get(result["id"], [])

    return results


def get_menu(db: Session, restaurant_id: str) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found", status_code=404)
    dishes = (
        db.execute(
            select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
        )
        .scalars()
        .all()
    )
    info = {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        # Sanitized (Phase 4): injected instructions never reach clients/LLMs.
        "description": sanitize_description(restaurant.description),
        "rating": restaurant.rating,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
        "lat": restaurant.lat,
        "lng": restaurant.lng,
        "open_hours": restaurant.open_hours,
    }
    return {
        **info,
        "restaurant": info,
        "dishes": [_dish_dict(d) for d in dishes],
    }


def _dish_dict(dish: Dish) -> dict:
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
    }


# --------------------------------------------------------------------------- #
# Cart helpers
# --------------------------------------------------------------------------- #
def _open_cart(db: Session, user_id: int) -> Cart | None:
    return db.scalar(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == "open")
        .order_by(Cart.id.desc())
    )


def _cart_items(db: Session, cart_id: int) -> list[CartItem]:
    return (
        db.execute(
            select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.id)
        )
        .scalars()
        .all()
    )


def _invalidate_confirmation(cart: Cart) -> None:
    cart.confirmation_id = None
    cart.confirmation_expires_at = None
    cart.confirmation_cart_hash = None
    cart.confirmation_count = 0


def _cart_dict(db: Session, cart: Cart | None, user_id: int) -> dict:
    if cart is None:
        return {
            "cart_id": None,
            "user_id": user_id,
            "restaurant_id": None,
            "status": "open",
            "items": [],
            "total": 0,
        }
    items = _cart_items(db, cart.id)
    item_dicts = []
    total = 0
    for item in items:
        dish = db.get(Dish, item.dish_id)
        line_total = item.unit_price * item.qty
        total += line_total
        item_dicts.append(
            {
                "dish_id": item.dish_id,
                "name": dish.name if dish else None,
                "veg_type": dish.veg_type if dish else None,
                "qty": item.qty,
                "unit_price": item.unit_price,
                "line_total": line_total,
            }
        )
    return {
        "cart_id": cart.id,
        "user_id": cart.user_id,
        "restaurant_id": cart.restaurant_id,
        "status": cart.status,
        "items": item_dicts,
        "total": total,
    }


def _cart_hash(user_id: int, cart: Cart, items: list[CartItem], total: int) -> str:
    payload = {
        "user_id": user_id,
        "restaurant_id": cart.restaurant_id,
        "total": total,
        "items": sorted(
            ({"dish_id": i.dish_id, "qty": i.qty, "unit_price": i.unit_price} for i in items),
            key=lambda x: x["dish_id"],
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def view_cart(db: Session, user: User) -> dict:
    return _cart_dict(db, _open_cart(db, user.id), user.id)


def add_to_cart(db: Session, user: User, dish_id: str, qty: int = 1) -> dict:
    if qty is None or int(qty) < 1:
        raise CommerceError("qty must be at least 1")
    qty = int(qty)

    dish = db.get(Dish, dish_id)
    if dish is None:
        raise CommerceError("Dish not found", status_code=404)
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found", status_code=404)
    if not restaurant.is_open:
        raise CommerceError(f"Restaurant {restaurant.id} is closed")
    _validate_dish_for_user(dish, user)

    cart = _open_cart(db, user.id)
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=dish.restaurant_id, status="open")
        db.add(cart)
        db.flush()
    else:
        existing = _cart_items(db, cart.id)
        if existing and cart.restaurant_id != dish.restaurant_id:
            raise CommerceError(
                "Cart already contains items from another restaurant "
                f"({cart.restaurant_id}); clear the cart first"
            )
        if not existing:
            # Empty cart: adopt the new dish's restaurant.
            cart.restaurant_id = dish.restaurant_id

    item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    )
    if item is None:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                qty=qty,
                unit_price=int(dish.price or 0),  # server-side price snapshot
            )
        )
    else:
        item.qty += qty

    # NOTE: the pending confirmation is deliberately NOT cleared here.
    # place_order recomputes the cart hash and rejects with a clear
    # "cart changed since preview" error if contents differ.
    db.commit()
    return _cart_dict(db, cart, user.id)


def update_cart_item(db: Session, user: User, dish_id: str, qty: int) -> dict:
    """Set an item's quantity; qty=0 removes the item."""
    if qty is None or int(qty) < 0:
        raise CommerceError("qty must be at least 0")
    cart = _open_cart(db, user.id)
    if cart is None:
        raise CommerceError("Cart is empty", status_code=404)
    item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    )
    if item is None:
        raise CommerceError("Item not in cart", status_code=404)
    if int(qty) == 0:
        db.delete(item)
    else:
        item.qty = int(qty)
    # Confirmation retained; place_order's cart-hash check rejects stale ids.
    db.commit()
    return _cart_dict(db, cart, user.id)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict:
    return update_cart_item(db, user, dish_id, 0)


def clear_cart(db: Session, user: User) -> dict:
    cart = _open_cart(db, user.id)
    if cart is not None:
        for item in _cart_items(db, cart.id):
            db.delete(item)
        _invalidate_confirmation(cart)
        db.commit()
    return view_cart(db, user)


# --------------------------------------------------------------------------- #
# Preview / place with confirmation id
# --------------------------------------------------------------------------- #
def preview_order(db: Session, user: User) -> dict:
    cart = _open_cart(db, user.id)
    if cart is None:
        raise CommerceError("Cart is empty")
    items = _cart_items(db, cart.id)
    if not items:
        raise CommerceError("Cart is empty")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found", status_code=404)
    if not restaurant.is_open:
        raise CommerceError(f"Restaurant {restaurant.id} is closed")

    # Re-validate every dish against current data (prices may have changed
    # their snapshot relevance; diet/allergen rules are re-checked here).
    min_prep = None
    for item in items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise CommerceError(f"Dish {item.dish_id} no longer exists", status_code=404)
        _validate_dish_for_user(dish, user)
        if dish.prep_minutes is not None:
            min_prep = dish.prep_minutes if min_prep is None else min(min_prep, dish.prep_minutes)

    cart_view = _cart_dict(db, cart, user.id)
    total = cart_view["total"]
    cart_hash = _cart_hash(user.id, cart, items, total)

    if cart.confirmation_cart_hash != cart_hash:
        cart.confirmation_count = 0
    cart.confirmation_count = (cart.confirmation_count or 0) + 1

    confirmation_id = secrets.token_urlsafe(24)
    expires_at = _now() + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
    cart.confirmation_id = confirmation_id
    cart.confirmation_expires_at = expires_at
    cart.confirmation_cart_hash = cart_hash
    db.commit()

    requires_extra = requires_extra_confirmation(total) and cart.confirmation_count < 2
    return {
        **cart_view,
        "eta_minutes": eta_minutes(
            prep_minutes=min_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_lat=user.lat,
            user_lng=user.lng,
            user_city=user.city,
            restaurant_city=restaurant.city,
        ),
        "confirmation_id": confirmation_id,
        "confirmation_expires_at": expires_at.isoformat(),
        "expires_in_seconds": CONFIRMATION_TTL_SECONDS,
        "requires_extra_confirmation": requires_extra,
        "requires_reconfirmation": requires_extra,
        "needs_extra_confirmation": requires_extra,
        "confirmation_count": cart.confirmation_count,
        "total": total,
    }


def place_order(db: Session, user: User, confirmation_id: str | None) -> dict:
    if not confirmation_id:
        raise CommerceError(
            "place_order requires a valid confirmation_id from preview_order"
        )

    cart = _open_cart(db, user.id)
    if cart is None:
        raise CommerceError("No open cart to place")
    items = _cart_items(db, cart.id)
    if not items:
        raise CommerceError("Cart is empty")

    if not cart.confirmation_id or not secrets.compare_digest(
        str(cart.confirmation_id), str(confirmation_id)
    ):
        raise CommerceError("Invalid confirmation_id")

    expires_at = _aware(cart.confirmation_expires_at)
    if expires_at is None or expires_at <= _now():
        raise CommerceError("Confirmation expired; call preview_order again")

    cart_view = _cart_dict(db, cart, user.id)
    total = cart_view["total"]
    current_hash = _cart_hash(user.id, cart, items, total)
    if not cart.confirmation_cart_hash or not secrets.compare_digest(
        str(cart.confirmation_cart_hash), current_hash
    ):
        raise CommerceError("Cart changed since preview; call preview_order again")

    if requires_extra_confirmation(total) and (cart.confirmation_count or 0) < 2:
        raise CommerceError(
            "Order total above 2000 requires extra confirmation; "
            "call preview_order again and reconfirm"
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("Restaurant not found", status_code=404)
    if not restaurant.is_open:
        raise CommerceError(f"Restaurant {restaurant.id} is closed")

    for item in items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise CommerceError(f"Dish {item.dish_id} no longer exists", status_code=404)
        _validate_dish_for_user(dish, user)

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        cart_id=cart.id,
        status="PLACED",
        total=total,
        confirmation_id=cart.confirmation_id,
        confirmation_expires_at=expires_at,
    )
    db.add(order)
    db.flush()
    db.add(OrderEvent(order_id=order.id, status="PLACED", at=_now()))

    cart.status = "placed"
    _invalidate_confirmation(cart)  # single use: confirmation consumed here
    db.commit()
    db.refresh(order)
    return _order_dict(db, order)


# --------------------------------------------------------------------------- #
# Orders: lazy simulator, track, cancel
# --------------------------------------------------------------------------- #
def stage_seconds() -> float:
    """Seconds per status stage (SIM_STAGE_SECONDS wins, else SIM_SPEED)."""
    raw = os.getenv("SIM_STAGE_SECONDS") or os.getenv("SIM_SPEED")
    if raw is None:
        return DEFAULT_STAGE_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_STAGE_SECONDS
    return value if value > 0 else DEFAULT_STAGE_SECONDS


def advance_order_status(db: Session, order: Order) -> Order:
    """Lazily advance PLACED->...->DELIVERED based on elapsed time.

    Stage k begins at created_at + k * SIM_SPEED (seconds per stage,
    default 5). Each skipped stage gets an order_events row.
    """
    if order.status in TERMINAL_STATUSES or order.status not in STATUS_FLOW:
        return order
    created_at = _aware(order.created_at)
    if created_at is None:
        return order
    per_stage = stage_seconds()
    elapsed = (_now() - created_at).total_seconds()
    desired_idx = min(len(STATUS_FLOW) - 1, max(0, int(elapsed // per_stage)))
    current_idx = STATUS_FLOW.index(order.status)
    if desired_idx <= current_idx:
        return order
    for k in range(current_idx + 1, desired_idx + 1):
        db.add(
            OrderEvent(
                order_id=order.id,
                status=STATUS_FLOW[k],
                at=created_at + timedelta(seconds=per_stage * k),
            )
        )
    order.status = STATUS_FLOW[desired_idx]
    db.commit()
    return order


def _order_dict(db: Session, order: Order) -> dict:
    items: list[dict] = []
    if order.cart_id is not None:
        for item in _cart_items(db, order.cart_id):
            dish = db.get(Dish, item.dish_id)
            items.append(
                {
                    "dish_id": item.dish_id,
                    "name": dish.name if dish else None,
                    "veg_type": dish.veg_type if dish else None,
                    "qty": item.qty,
                    "unit_price": item.unit_price,
                    "line_total": item.unit_price * item.qty,
                }
            )
    return {
        "id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "cart_id": order.cart_id,
        "status": order.status,
        "total": order.total,
        "confirmation_id": order.confirmation_id,
        "created_at": _aware(order.created_at).isoformat() if order.created_at else None,
        "items": items,
    }


def _own_order(db: Session, user: User, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise CommerceError("Order not found", status_code=404)
    return order


def track_order(db: Session, user: User, order_id: int) -> dict:
    order = advance_order_status(db, _own_order(db, user, order_id))
    return _order_dict(db, order)


def get_order(db: Session, user: User, order_id: int) -> dict:
    return track_order(db, user, order_id)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = (
        db.execute(
            select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
        )
        .scalars()
        .all()
    )
    return [_order_dict(db, advance_order_status(db, o)) for o in orders]


def cancel_order(db: Session, user: User, order_id: int) -> dict:
    order = advance_order_status(db, _own_order(db, user, order_id))
    if order.status not in ("PLACED", "ACCEPTED"):
        raise CommerceError(
            f"Order in status {order.status} can no longer be cancelled"
        )
    order.status = "CANCELLED"
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", at=_now()))
    db.commit()
    return _order_dict(db, order)
