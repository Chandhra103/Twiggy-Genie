r"""Part 2 tests: diet and allergen enforcement everywhere.

Backend guardrails live in packages/core/guardrails.py and are enforced in
packages/core/commerce.py (add_to_cart / preview_order / place_order).
These tests exercise REST, the MCP tool functions directly (same service
layer the MCP server calls), and confirm valid adds still work.
Run: .\.venv\Scripts\python.exe -m pytest tests/test_part2_diet_allergen.py -q
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import SessionLocal, User
from apps.mcp.server import add_to_cart as mcp_add_to_cart, current_user_id
from packages.core.guardrails import (
    allergen_conflicts,
    diet_allows,
    dish_violations,
)

# Dish ids from the dataset (ids preserved exactly as given).
CHICKEN_BIRYANI = "D0083"   # nonveg, R004
EGG_BIRYANI = "D0077"       # egg, R004
NON_JAIN_VEG = "D0001"      # veg, jain_friendly=False, R001
PEANUT_DISH = "D0010"       # veg, jain, {peanut}, R001
SAFE_VEG = "D0008"          # veg, no allergens, R001


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _make_user(db, diet, allergens, city="Bengaluru"):
    import uuid

    user = User(
        email=f"p2-{uuid.uuid4().hex[:12]}@test.local",
        password_hash="not-used-in-tests",
        city=city,
        diet=diet,
        allergens=[str(a).lower() for a in allergens],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.id, {"Authorization": f"Bearer {create_token(db, user.id)}"}


def _add_rest(client, headers, dish_id):
    return client.post("/cart/items", json={"dish_id": dish_id, "qty": 1}, headers=headers)


# ---------------- REST API enforcement ----------------


def test_rest_blocks_incompatible_dishes(db):
    cases = [
        ("veg", [], CHICKEN_BIRYANI, "diet"),
        ("veg", [], EGG_BIRYANI, "diet"),
        ("veg", ["peanut"], PEANUT_DISH, "allergen"),
        ("jain", [], NON_JAIN_VEG, "diet"),
        ("eggetarian", [], CHICKEN_BIRYANI, "diet"),
        ("nonveg", ["peanut"], PEANUT_DISH, "allergen"),
    ]
    for diet, allergens, dish_id, reason in cases:
        _, headers = _make_user(db, diet, allergens)
        with TestClient(app) as c:
            r = _add_rest(c, headers, dish_id)
        assert r.status_code == 400, (diet, allergens, dish_id, r.text)
        assert reason in r.json()["detail"].lower(), (diet, allergens, dish_id, r.text)


def test_rest_allows_compatible_dish(db):
    _, headers = _make_user(db, "veg", [])
    with TestClient(app) as c:
        r = _add_rest(c, headers, SAFE_VEG)
    assert r.status_code == 201, r.text


def test_rest_preview_blocks_after_profile_change(db):
    user_id, headers = _make_user(db, "nonveg", [])
    with TestClient(app) as c:
        assert c.post("/cart/items", json={"dish_id": PEANUT_DISH, "qty": 1}, headers=headers).status_code == 201
    # Tighten the profile: add peanut allergy. Preview must now refuse.
    db_user = db.get(User, user_id)
    db_user.allergens = ["peanut"]
    db.commit()
    with TestClient(app) as c:
        r = c.post("/cart/preview", json={}, headers=headers)
    assert r.status_code == 400, r.text
    assert "peanut" in r.json()["detail"].lower()


# ---------------- MCP tool enforcement (same service layer) ----------------


@contextmanager
def _as_user(user_id):
    token = current_user_id.set(user_id)
    try:
        yield
    finally:
        current_user_id.reset(token)


def test_mcp_tool_blocks_incompatible_dishes(db):
    cases = [
        ("veg", [], CHICKEN_BIRYANI),
        ("veg", [], EGG_BIRYANI),
        ("veg", ["peanut"], PEANUT_DISH),
        ("jain", [], NON_JAIN_VEG),
        ("eggetarian", [], CHICKEN_BIRYANI),
        ("nonveg", ["peanut"], PEANUT_DISH),
    ]
    for diet, allergens, dish_id in cases:
        user_id, _ = _make_user(db, diet, allergens)
        with _as_user(user_id):
            with pytest.raises(Exception):
                mcp_add_to_cart(dish_id=dish_id, qty=1)


def test_mcp_tool_allows_compatible_dish(db):
    user_id, _ = _make_user(db, "veg", [])
    with _as_user(user_id):
        cart = mcp_add_to_cart(dish_id=SAFE_VEG, qty=1)
    assert cart.total > 0


# ---------------- Pure guardrail units ----------------


def test_diet_matrix_and_allergen_conflicts():
    assert diet_allows("veg", False, "veg") and not diet_allows("nonveg", False, "veg")
    assert diet_allows("egg", False, "eggetarian") and not diet_allows("nonveg", False, "eggetarian")
    assert diet_allows("veg", True, "jain") and not diet_allows("veg", False, "jain")
    assert diet_allows("nonveg", False, "nonveg")
    assert diet_allows("veg", False, "nonveg")  # nonveg diet allows everything
    assert not diet_allows("veg", True, "keto")  # unknown diet fails closed
    assert allergen_conflicts(["Peanut"], ["peanut"]) == ["peanut"]
    assert allergen_conflicts(["soy"], ["peanut", "dairy"]) == []


def test_dish_violations_reports_reasons():
    dish = {"allergens": ["peanut"], "veg_type": "nonveg", "jain_friendly": False}
    reasons = dish_violations(dish, diet="veg", user_allergens=["peanut"])
    assert len(reasons) == 2
    assert dish_violations({"allergens": [], "veg_type": "veg", "jain_friendly": False}, diet="veg", user_allergens=["peanut"]) == []
