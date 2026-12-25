r"""G3 tests: SSE live order tracking (GET /orders/{id}/events).

Run: .\.venv\Scripts\python.exe -m pytest tests/test_g3_tracking.py -q
"""

from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import SessionLocal, User
from packages.core import commerce

FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def _make_user_token():
    db = SessionLocal()
    try:
        user = User(
            email=f"g3-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id, create_token(db, user.id)
    finally:
        db.close()


def _place_order(user_id, dish_id="D0001"):
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        commerce.add_to_cart(db, user, dish_id, 1)
        preview = commerce.preview_order(db, user)
        return commerce.place_order(db, user, preview["confirmation_id"])
    finally:
        db.close()


@pytest.fixture()
def fast_simulator(monkeypatch):
    monkeypatch.setenv("SIM_SPEED", "0.3")


def test_order_events_streams_status_flow(fast_simulator):
    user_id, token = _make_user_token()
    order = _place_order(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        with client.stream("GET", f"/orders/{order['id']}/events", headers=headers) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers.get("content-type", "")
            statuses = []
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                ev = json.loads(line[6:])
                if ev.get("type") == "order_status":
                    statuses.append(ev["status"])
                if statuses and statuses[-1] == "DELIVERED":
                    break
    assert statuses, "no status events received"
    assert statuses[-1] == "DELIVERED"
    # monotonic progression through the flow (first observed may be PLACED
    # or later depending on timing, but order must be a flow suffix)
    indices = [FLOW.index(s) for s in statuses]
    assert indices == sorted(indices) and len(set(indices)) == len(indices)
    assert indices[-1] == len(FLOW) - 1


def test_order_events_requires_auth_and_ownership(fast_simulator):
    user_id, token = _make_user_token()
    other_id, _other_token = _make_user_token()
    order = _place_order(user_id)
    with TestClient(app) as client:
        assert client.get(f"/orders/{order['id']}/events").status_code == 401
        resp = client.get(
            f"/orders/{order['id']}/events",
            headers={"Authorization": f"Bearer {_other_token}"},
        )
        assert resp.status_code == 404
