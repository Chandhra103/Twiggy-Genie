r"""Phase 3 tests: carts, orders, preview/place confirmation, simulator.

Uses a real (seeded) Postgres via DATABASE_URL and FastAPI's TestClient.
Run from repo root:  .\.venv\Scripts\python.exe -m pytest tests/test_phase3.py -q
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import Cart, Dish, Order, Restaurant, SessionLocal, User

os.environ.setdefault("SIM_SPEED", "5")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def make_user(diet="nonveg", allergens=None, city="Bengaluru"):
    db = SessionLocal()
    try:
        user = User(
            email=f"p3-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city=city,
            diet=diet,
            allergens=allergens or [],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(db, user.id)
        return user.id, {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def dish_for(restaurant_id=None, veg_type=None):
    db = SessionLocal()
    try:
        stmt = select(Dish)
        if restaurant_id:
            stmt = stmt.where(Dish.restaurant_id == restaurant_id)
        if veg_type:
            stmt = stmt.where(Dish.veg_type == veg_type)
        stmt = stmt.order_by(Dish.id)
        dish = db.execute(stmt).scalars().first()
        return dish.id, dish.restaurant_id, dish.price
    finally:
        db.close()


def closed_dish():
    db = SessionLocal()
    try:
        rest = db.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
        dish = db.scalar(select(Dish).where(Dish.restaurant_id == rest.id).order_by(Dish.id))
        return dish.id
    finally:
        db.close()


def backdate_order(order_id, seconds):
    db = SessionLocal()
    try:
        order = db.get(Order, order_id)
        order.created_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
        db.commit()
    finally:
        db.close()


def expire_confirmation(user_id):
    db = SessionLocal()
    try:
        cart = db.scalar(
            select(Cart).where(Cart.user_id == user_id, Cart.status == "open")
        )
        cart.confirmation_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_cart_requires_auth(client):
    assert client.get("/cart").status_code == 401


def test_add_view_update_remove(client):
    _, headers = make_user(diet="nonveg")
    dish_id, _rest, price = dish_for()

    r = client.post("/cart/items", json={"dish_id": dish_id, "qty": 2}, headers=headers)
    assert r.status_code == 201, r.text
    cart = r.json()
    assert cart["total"] == price * 2  # server-side total
    assert cart["items"][0]["unit_price"] == price

    r = client.patch(f"/cart/items/{dish_id}", json={"qty": 3}, headers=headers)
    assert r.json()["total"] == price * 3

    r = client.patch(f"/cart/items/{dish_id}", json={"qty": 0}, headers=headers)
    assert r.json()["items"] == [] and r.json()["total"] == 0


def test_single_restaurant_per_cart(client):
    _, headers = make_user(diet="nonveg")
    d1, r1, _ = dish_for()
    d2, r2, _ = dish_for()
    # find a dish from a different restaurant
    db = SessionLocal()
    try:
        other = db.scalar(
            select(Dish).where(Dish.restaurant_id != r1).order_by(Dish.id)
        )
        other_id = other.id
    finally:
        db.close()
    assert client.post("/cart/items", json={"dish_id": d1}, headers=headers).status_code == 201
    r = client.post("/cart/items", json={"dish_id": other_id}, headers=headers)
    assert r.status_code == 400, r.text


def test_closed_restaurant_rejected(client):
    _, headers = make_user(diet="nonveg")
    r = client.post("/cart/items", json={"dish_id": closed_dish()}, headers=headers)
    assert r.status_code == 400
    assert "closed" in r.json()["detail"].lower()


def test_preview_place_happy_path_and_single_use(client):
    _, headers = make_user(diet="nonveg")
    dish_id, _rest, price = dish_for()
    client.post("/cart/items", json={"dish_id": dish_id, "qty": 1}, headers=headers)

    # place without / with bogus confirmation must fail
    assert client.post("/orders", json={}, headers=headers).status_code == 400
    r = client.post("/orders", json={"confirmation_id": "bogus"}, headers=headers)
    assert r.status_code == 400

    preview = client.post("/cart/preview", json={}, headers=headers).json()
    assert preview["total"] == price
    cid = preview["confirmation_id"]
    assert preview["expires_in_seconds"] == 300
    assert preview["requires_extra_confirmation"] is False

    r = client.post("/orders", json={"confirmation_id": cid}, headers=headers)
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] == "PLACED" and order["total"] == price
    assert len(order["items"]) == 1

    # single use: same id cannot place again (new cart, old id)
    client.post("/cart/items", json={"dish_id": dish_id}, headers=headers)
    r = client.post("/orders", json={"confirmation_id": cid}, headers=headers)
    assert r.status_code == 400


def test_cart_hash_invalidation(client):
    _, headers = make_user(diet="nonveg")
    dish_id, _rest, _price = dish_for()
    client.post("/cart/items", json={"dish_id": dish_id, "qty": 1}, headers=headers)
    cid = client.post("/cart/preview", json={}, headers=headers).json()["confirmation_id"]
    client.patch(f"/cart/items/{dish_id}", json={"qty": 5}, headers=headers)
    r = client.post("/orders", json={"confirmation_id": cid}, headers=headers)
    assert r.status_code == 400
    assert "changed since preview" in r.json()["detail"]


def test_confirmation_expiry(client):
    user_id, headers = make_user(diet="nonveg")
    dish_id, _rest, _price = dish_for()
    client.post("/cart/items", json={"dish_id": dish_id}, headers=headers)
    cid = client.post("/cart/preview", json={}, headers=headers).json()["confirmation_id"]
    expire_confirmation(user_id)
    r = client.post("/orders", json={"confirmation_id": cid}, headers=headers)
    assert r.status_code == 400
    assert "expired" in r.json()["detail"].lower()


def test_high_value_requires_extra_confirmation(client):
    _, headers = make_user(diet="nonveg")
    dish_id, _rest, price = dish_for()
    qty = 2000 // price + 1  # total > 2000
    client.post("/cart/items", json={"dish_id": dish_id, "qty": qty}, headers=headers)

    p1 = client.post("/cart/preview", json={}, headers=headers).json()
    assert p1["total"] > 2000 and p1["requires_extra_confirmation"] is True
    r = client.post("/orders", json={"confirmation_id": p1["confirmation_id"]}, headers=headers)
    assert r.status_code == 400  # first confirmation insufficient

    p2 = client.post("/cart/preview", json={}, headers=headers).json()
    assert p2["requires_extra_confirmation"] is False
    r = client.post("/orders", json={"confirmation_id": p2["confirmation_id"]}, headers=headers)
    assert r.status_code == 201, r.text


def _place_one(client, headers):
    dish_id, _rest, _price = dish_for()
    client.post("/cart/items", json={"dish_id": dish_id}, headers=headers)
    cid = client.post("/cart/preview", json={}, headers=headers).json()["confirmation_id"]
    return client.post("/orders", json={"confirmation_id": cid}, headers=headers).json()


def test_cancel_only_placed_or_accepted(client, monkeypatch):
    monkeypatch.setenv("SIM_SPEED", "5")
    _, headers = make_user(diet="nonveg")
    order = _place_one(client, headers)
    r = client.post(f"/orders/{order['id']}/cancel", headers=headers)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    # cancelling again fails (terminal state)
    assert client.post(f"/orders/{order['id']}/cancel", headers=headers).status_code == 400

    order2 = _place_one(client, headers)
    backdate_order(order2["id"], seconds=60)  # far past DELIVERED at 5s/stage
    tracked = client.get(f"/orders/{order2['id']}", headers=headers).json()
    assert tracked["status"] == "DELIVERED"
    assert client.post(f"/orders/{order2['id']}/cancel", headers=headers).status_code == 400


def test_lazy_simulator_advances(client, monkeypatch):
    monkeypatch.setenv("SIM_SPEED", "5")
    _, headers = make_user(diet="nonveg")
    order = _place_one(client, headers)
    tracked = client.get(f"/orders/{order['id']}", headers=headers).json()
    assert tracked["status"] == "PLACED"

    backdate_order(order["id"], seconds=6)  # just past stage 1 (5s)
    tracked = client.get(f"/orders/{order['id']}", headers=headers).json()
    assert tracked["status"] == "ACCEPTED"

    backdate_order(order["id"], seconds=26)  # past all stages
    tracked = client.get(f"/orders/{order['id']}", headers=headers).json()
    assert tracked["status"] == "DELIVERED"

    # events were recorded for every transition
    db = SessionLocal()
    try:
        from apps.api.models import OrderEvent

        statuses = db.execute(
            select(OrderEvent.status).where(OrderEvent.order_id == order["id"]).order_by(OrderEvent.id)
        ).scalars().all()
    finally:
        db.close()
    assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def test_order_ownership(client):
    _, headers_a = make_user(diet="nonveg")
    _, headers_b = make_user(diet="nonveg")
    order = _place_one(client, headers_a)
    assert client.get(f"/orders/{order['id']}", headers=headers_b).status_code == 404


def test_search_and_menu_still_work(client):
    r = client.get("/restaurants?city=Bengaluru&veg=true")
    assert r.status_code == 200 and len(r.json()) == 20
    menu = client.get("/restaurants/R001/menu").json()
    assert len(menu["dishes"]) == 25
