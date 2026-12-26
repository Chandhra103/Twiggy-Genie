r"""Part 2 (follow-up) tests: confirmation card, friendly 429, preview ETA.

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part2_ui_followup.py -q
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.auth import create_token
from apps.api.main import app
from apps.api.models import SessionLocal, User

ROOT = Path(__file__).resolve().parents[1]


def test_page_has_confirmation_card_and_trace():
    web = ROOT / "apps" / "web"
    page = (web / "app" / "page.tsx").read_text(encoding="utf-8")
    components = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted((web / "components").glob("*.tsx"))
    )
    combined = page + "\n" + components
    # confirmation card with items/total/ETA and Yes/No (ConfirmationCard component)
    assert "Place this order?" in combined
    assert "Place order" in combined
    assert "eta_minutes" in combined
    assert "pendingPreview" in page and "ConfirmationCard" in page
    # visible tool trace (name + args + result summary) is retained
    assert "tool_call" in page and "tool_result" in page
    assert "resultText" in combined
    # preview results populate the card
    assert 'ev.name === "preview_order"' in page


def test_route_has_friendly_429_message():
    route = (ROOT / "apps" / "web" / "app" / "api" / "chat" / "route.ts").read_text(
        encoding="utf-8"
    )
    assert "rate limit" in route
    assert "wait a few seconds and try again" in route
    # cart panel updates after edit tools too
    assert "update_cart_item" in route and "remove_from_cart" in route


def test_preview_includes_eta():
    db = SessionLocal()
    try:
        user = User(
            email=f"p2ui-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(db, user.id)
    finally:
        db.close()
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        add = client.post("/cart/items", json={"dish_id": "D0001", "qty": 1}, headers=headers)
        assert add.status_code == 201, add.text
        preview = client.post("/cart/preview", json={}, headers=headers)
        assert preview.status_code == 200, preview.text
        body = preview.json()
        assert isinstance(body.get("eta_minutes"), int) and body["eta_minutes"] > 0
        assert body["total"] == 343
