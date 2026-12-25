r"""Preference memory (G2): suggest a user's "usual" from order history.

The agent already gets a per-user cart/orders via MCP, but nothing
summarized what the user usually orders. `suggest_usual` computes that
from past (non-cancelled) orders: the most frequently ordered dish
(ties broken by quantity, then recency), with the quantity from the most
recent order containing it.

Run the demo seeder (creates a test user with two past orders):
    .\.venv\Scripts\python.exe -m packages.core.preferences
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from apps.api.models import CartItem, Dish, Order, Restaurant, User  # noqa: E402
from packages.core import commerce  # noqa: E402

DEMO_EMAIL = "usual.demo@twiggy.local"


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def suggest_usual(db: Session, user: User) -> dict | None:
    """Return the user's usual dish suggestion, or None if no history."""
    orders = (
        db.execute(
            select(Order)
            .where(Order.user_id == user.id, Order.status != "CANCELLED")
            .order_by(Order.created_at.desc())
        )
        .scalars()
        .all()
    )
    # dish_id -> stats; orders are newest-first, so the first time we see a
    # dish is its most recent order (usual quantity comes from there).
    stats: dict[str, dict] = {}
    for order in orders:
        if order.cart_id is None:
            continue
        items = (
            db.execute(select(CartItem).where(CartItem.cart_id == order.cart_id))
            .scalars()
            .all()
        )
        for item in items:
            entry = stats.setdefault(
                item.dish_id,
                {
                    "dish_id": item.dish_id,
                    "orders_count": 0,
                    "total_qty": 0,
                    "usual_qty": None,
                    "last_order_id": None,
                    "last_ordered_at": None,
                    "restaurant_id": order.restaurant_id,
                },
            )
            entry["orders_count"] += 1
            entry["total_qty"] += int(item.qty or 0)
            if entry["usual_qty"] is None:
                entry["usual_qty"] = int(item.qty or 0)
                entry["last_order_id"] = order.id
                entry["last_ordered_at"] = _aware(order.created_at)
                entry["restaurant_id"] = order.restaurant_id

    if not stats:
        return None

    def rank(entry: dict):
        last = entry["last_ordered_at"] or datetime.min.replace(tzinfo=timezone.utc)
        return (entry["orders_count"], entry["total_qty"], last)

    best = max(stats.values(), key=rank)
    dish = db.get(Dish, best["dish_id"])
    restaurant = db.get(Restaurant, best["restaurant_id"])
    dish_name = dish.name if dish else best["dish_id"]
    restaurant_name = restaurant.name if restaurant else best["restaurant_id"]
    qty = best["usual_qty"] or 1
    return {
        "dish_id": best["dish_id"],
        "name": dish_name,
        "restaurant_id": best["restaurant_id"],
        "restaurant_name": restaurant_name,
        "usual_qty": qty,
        "times_ordered": best["orders_count"],
        "last_order_id": best["last_order_id"],
        "last_ordered_at": best["last_ordered_at"].isoformat()
        if best["last_ordered_at"]
        else None,
        "suggestion_text": (
            f"Your usual is {qty} × {dish_name} from {restaurant_name} — "
            f"want me to order that again?"
        ),
    }


def _place(db: Session, user: User, dish_id: str, qty: int) -> dict:
    commerce.add_to_cart(db, user, dish_id, qty)
    preview = commerce.preview_order(db, user)
    if preview.get("requires_extra_confirmation"):
        preview = commerce.preview_order(db, user)
    return commerce.place_order(db, user, preview["confirmation_id"])


def seed_demo_user(db: Session) -> tuple[User, dict | None]:
    """Idempotent: demo user with two past orders of the same dish."""
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(
            email=DEMO_EMAIL,
            password_hash="not-used-demo",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    usual = suggest_usual(db, user)
    if usual is not None:
        return user, usual

    dish = db.scalar(
        select(Dish)
        .join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(Restaurant.is_open.is_(True))
        .order_by(Dish.id)
    )
    assert dish is not None, "no open dishes to seed demo orders from"
    _place(db, user, dish.id, 1)  # past order 1: 1x
    _place(db, user, dish.id, 2)  # past order 2: 2x (usual qty = 2)
    return user, suggest_usual(db, user)


def main() -> None:
    from apps.api.models import SessionLocal

    db = SessionLocal()
    try:
        user, usual = seed_demo_user(db)
        print(f"demo user: id={user.id} email={user.email}")
        if usual:
            print(f"usual: {usual['suggestion_text']}")
            print(f"dish_id={usual['dish_id']} usual_qty={usual['usual_qty']} times_ordered={usual['times_ordered']}")
        else:
            print("usual: none")
    finally:
        db.close()


if __name__ == "__main__":
    main()
