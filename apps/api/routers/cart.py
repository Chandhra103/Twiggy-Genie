"""Cart + order endpoints (Phase 3). All require a bearer token.

    POST   /cart/items                 add item (creates the open cart)
    GET    /cart                       view current cart
    PATCH  /cart/items/{dish_id}       set qty (0 removes)
    DELETE /cart/items/{dish_id}       remove item
    DELETE /cart                       clear cart
    POST   /cart/preview  (alias POST /orders/preview)
    POST   /orders                     place order {confirmation_id}
    GET    /orders                     list my orders (lazy status advance)
    GET    /orders/{order_id}          track one order
    POST   /orders/{order_id}/cancel   cancel (PLACED/ACCEPTED only)
"""

from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.models import SessionLocal, User
from apps.api.schemas import (
    AddToCartRequest,
    CartOut,
    OrderOut,
    PlaceOrderRequest,
    PreviewOut,
    UpdateCartItemRequest,
)
from packages.core import commerce
from packages.core.preferences import suggest_usual

router = APIRouter(tags=["cart", "orders"])


def _run(fn):
    try:
        return fn()
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/cart/items", response_model=CartOut, status_code=201)
def add_item(
    payload: AddToCartRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.add_to_cart(db, user, payload.dish_id, payload.qty))


@router.get("/cart", response_model=CartOut)
def view_cart(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    return commerce.view_cart(db, user)


@router.patch("/cart/items/{dish_id}", response_model=CartOut)
def update_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.update_cart_item(db, user, dish_id, payload.qty))


@router.delete("/cart/items/{dish_id}", response_model=CartOut)
def remove_item(
    dish_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.remove_cart_item(db, user, dish_id))


@router.delete("/cart", response_model=CartOut)
def clear(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    return commerce.clear_cart(db, user)


@router.post("/cart/preview", response_model=PreviewOut)
@router.post("/orders/preview", response_model=PreviewOut)
def preview(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    return _run(lambda: commerce.preview_order(db, user))


@router.post("/orders", response_model=OrderOut, status_code=201)
def place(
    payload: PlaceOrderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.place_order(db, user, payload.confirmation_id))


@router.get("/orders", response_model=list[OrderOut])
def list_orders(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[dict]:
    return commerce.list_orders(db, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.track_order(db, user, order_id))


@router.get("/users/me/usual")
def usual(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Preference memory (G2): the user's most frequently ordered dish,
    plus the user profile (diet/allergens/city/budget) for the agent.
    """
    return {
        "usual": suggest_usual(db, user),
        "profile": {
            "diet": user.diet,
            "allergens": user.allergens or [],
            "city": user.city,
            "budget": user.default_budget,
        },
    }


@router.get("/orders/{order_id}/events")
def order_events(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """SSE stream of order status changes until a terminal status.

    Each event is `data: {"type":"order_status","order_id":...,"status":...}`.
    Statuses advance lazily via the shared simulator (SIM_SPEED) as the
    stream polls; the stream closes on DELIVERED or CANCELLED.
    """
    # Ownership/existence check before streaming starts (404 if not yours).
    try:
        commerce.track_order(db, user, order_id)
    except commerce.CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    user_id = user.id

    def generate():
        last_status = None
        while True:
            session = SessionLocal()
            try:
                fresh_user = session.get(User, user_id)
                current = commerce.track_order(session, fresh_user, order_id)
            except commerce.CommerceError as exc:
                yield f"data: {json.dumps({'type': 'error', 'message': exc.detail})}\n\n"
                return
            finally:
                session.close()
            status = current["status"]
            if status != last_status:
                yield (
                    "data: "
                    + json.dumps(
                        {
                            "type": "order_status",
                            "order_id": current["id"],
                            "status": status,
                            "total": current["total"],
                        }
                    )
                    + "\n\n"
                )
                last_status = status
            if status in commerce.TERMINAL_STATUSES:
                return
            poll = max(0.2, min(1.0, commerce.stage_seconds() / 2))
            time.sleep(poll)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    return _run(lambda: commerce.cancel_order(db, user, order_id))
