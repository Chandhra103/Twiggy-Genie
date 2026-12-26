r"""ETA tests (Phase 1 fix).

- Every restaurant's ETA for an eval-style user (no lat/lng) stays under 120 min.
- Search and cart preview return the same ETA for the same dish.
Run: .\.venv\Scripts\python.exe -m pytest tests/test_eta.py -q
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import Restaurant, SessionLocal, User
from packages.core.eta import eta_minutes

RESTAURANT_IDS = ["R108", "R001", "R021", "R041", "R061", "R081"]
MAX_ETA_MINUTES = 120


def _eta_for(restaurant) -> int:
    return eta_minutes(
        prep_minutes=10,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        restaurant_city=restaurant.city,
    )


def test_eta_under_cap_for_sample_restaurants():
    db = SessionLocal()
    try:
        rows = db.execute(
            select(Restaurant).where(Restaurant.id.in_(RESTAURANT_IDS))
        ).scalars().all()
        assert {r.id for r in rows} == set(RESTAURANT_IDS)
        for r in rows:
            assert _eta_for(r) <= MAX_ETA_MINUTES, f"{r.id} eta={_eta_for(r)} min"
    finally:
        db.close()


def test_all_restaurants_eta_under_cap():
    db = SessionLocal()
    try:
        rows = db.execute(select(Restaurant)).scalars().all()
        bad = [(r.id, _eta_for(r)) for r in rows if _eta_for(r) > MAX_ETA_MINUTES]
        assert not bad, bad
    finally:
        db.close()


def _make_eval_user(db) -> tuple[str, dict]:
    user = db.execute(
        select(User).where(User.email == "eta-test@example.com")
    ).scalars().first()
    if user is None:
        user = User(
            email="eta-test@example.com",
            password_hash="x",
            city="Bengaluru",
            diet="veg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user.id, {"Authorization": f"Bearer {create_token(db, user.id)}"}


def test_search_and_preview_eta_match():
    db = SessionLocal()
    try:
        user_id, headers = _make_eval_user(db)
    finally:
        db.close()

    with TestClient(app) as c:
        search = c.get("/restaurants?city=Bengaluru&max_eta=120", headers=headers)
        assert search.status_code == 200, search.text
        results = search.json()
        r001 = [r for r in results if r["id"] == "R001"]
        assert r001, "R001 should be found among Bengaluru results"
        search_eta = r001[0]["eta_minutes"]

        # Add D0001 (R001, Mysore Masala Dosa) and preview.
        add = c.post("/cart/items", json={"dish_id": "D0001", "qty": 1}, headers=headers)
        assert add.status_code == 201, add.text
        preview = c.post("/cart/preview", json={}, headers=headers)
        assert preview.status_code == 200, preview.text
        assert preview.json()["eta_minutes"] == search_eta, (
            f"preview eta {preview.json()['eta_minutes']} != search eta {search_eta}"
        )
