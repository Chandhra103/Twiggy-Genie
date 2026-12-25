r"""Part 3 tests: custom intents loader + preference memory (G2).

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part3_custom_preferences.py -q
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import Order, SessionLocal, User
from packages.core import commerce
from packages.core.preferences import seed_demo_user, suggest_usual
from packages.evals.load_custom_intents import load_custom_intents

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------ custom intents ----------------------------- #
def test_load_custom_intents_from_tmp_dir(tmp_path):
    (tmp_path / "a.json").write_text(
        json.dumps(
            [
                {
                    "id": 201,
                    "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
                    "text": "paneer butter masala please",
                    "expect": {"diet_ok": True},
                }
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "b.json").write_text(
        json.dumps({"text": "no id given", "profile": {"diet": "nonveg"}}),
        encoding="utf-8",
    )
    loaded = load_custom_intents(tmp_path)
    assert [i["id"] for i in loaded] == [201, 1002]
    assert loaded[1]["expect"] == {}  # defaulted
    assert loaded[0]["text"] == "paneer butter masala please"


def test_default_custom_dir_has_example_intent():
    loaded = load_custom_intents()
    assert len(loaded) >= 1
    assert any(str(i.get("text", "")).lower().find("biryani") >= 0 for i in loaded)


def test_load_custom_intents_missing_dir_is_empty(tmp_path):
    assert load_custom_intents(tmp_path / "does-not-exist") == []


# ---------------------------- preference memory ---------------------------- #
def _make_user(diet="nonveg"):
    db = SessionLocal()
    try:
        user = User(
            email=f"p3pref-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet=diet,
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _place(db, user, dish_id, qty):
    commerce.add_to_cart(db, user, dish_id, qty)
    preview = commerce.preview_order(db, user)
    if preview.get("requires_extra_confirmation"):
        preview = commerce.preview_order(db, user)
    return commerce.place_order(db, user, preview["confirmation_id"])


def test_suggest_usual_from_history():
    user = _make_user()
    db = SessionLocal()
    try:
        fresh = db.get(User, user.id)
        assert suggest_usual(db, fresh) is None

        _place(db, fresh, "D0002", 1)
        _place(db, fresh, "D0003", 1)
        _place(db, fresh, "D0002", 3)

        usual = suggest_usual(db, fresh)
        assert usual is not None
        assert usual["dish_id"] == "D0002"
        assert usual["usual_qty"] == 3  # from most recent order
        assert usual["times_ordered"] == 2
        assert "Your usual is" in usual["suggestion_text"]
    finally:
        db.close()


def test_seed_demo_user_idempotent():
    db = SessionLocal()
    try:
        user1, usual1 = seed_demo_user(db)
        user2, usual2 = seed_demo_user(db)
        assert user1.id == user2.id
        assert usual1 is not None and usual2 is not None
        assert usual1["dish_id"] == usual2["dish_id"]
        assert usual1["times_ordered"] == 2
        count = db.scalar(
            select(func.count())
            .select_from(Order)
            .where(Order.user_id == user1.id, Order.status != "CANCELLED")
        )
        assert count == 2
    finally:
        db.close()


def test_usual_endpoint():
    db = SessionLocal()
    try:
        user, usual = seed_demo_user(db)
        token = create_token(db, user.id)
    finally:
        db.close()
    with TestClient(app) as client:
        resp = client.get(
            "/users/me/usual", headers={"Authorization": f"Bearer {token}"}
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["usual"] is not None
    assert body["usual"]["dish_id"] == usual["dish_id"]
    assert body["usual"]["usual_qty"] == 2


def test_web_agent_uses_preference_memory():
    route = (ROOT / "apps" / "web" / "app" / "api" / "chat" / "route.ts").read_text(
        encoding="utf-8"
    )
    assert "/users/me/usual" in route
    assert "Preferencememory" not in route  # (typo guard, real string below)
    assert "Preference memory" in route
    page = (ROOT / "apps" / "web" / "app" / "page.tsx").read_text(encoding="utf-8")
    assert "/users/me/usual" in page
    assert "my usual" in page
