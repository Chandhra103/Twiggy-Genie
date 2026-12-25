r"""Part 4 (follow-up) security tests: confirmation-id abuse + MCP auth.

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part4_security_followup.py -q
"""

from __future__ import annotations

import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.api.auth import create_token
from apps.api.main import app as api_app
from apps.api.models import Cart, SessionLocal, User
from apps.mcp.server import app as mcp_app

ROOT = Path(__file__).resolve().parents[1]
DISH = "D0001"


def make_user():
    db = SessionLocal()
    try:
        user = User(
            email=f"sec-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(db, user.id)
        return user.id, {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def add_and_preview(client, headers):
    assert client.post("/cart/items", json={"dish_id": DISH}, headers=headers).status_code == 201
    return client.post("/cart/preview", json={}, headers=headers).json()


def test_place_order_rejects_missing_expired_reused_other_user():
    _ua, headers_a = make_user()
    _ub, headers_b = make_user()
    with TestClient(api_app) as client:
        # --- missing confirmation id ---
        add_and_preview(client, headers_a)
        r = client.post("/orders", json={}, headers=headers_a)
        assert r.status_code == 400 and "confirmation" in r.json()["detail"].lower()

        # --- happy path (consumes the confirmation) ---
        preview = client.post("/cart/preview", json={}, headers=headers_a).json()
        cid = preview["confirmation_id"]
        r = client.post("/orders", json={"confirmation_id": cid}, headers=headers_a)
        assert r.status_code == 201, r.text

        # --- reused confirmation id on a fresh cart ---
        client.post("/cart/items", json={"dish_id": DISH}, headers=headers_a)
        r = client.post("/orders", json={"confirmation_id": cid}, headers=headers_a)
        assert r.status_code == 400

        # --- other user's confirmation id ---
        preview_a = client.post("/cart/preview", json={}, headers=headers_a).json()
        client.post("/cart/items", json={"dish_id": DISH}, headers=headers_b)
        r = client.post(
            "/orders",
            json={"confirmation_id": preview_a["confirmation_id"]},
            headers=headers_b,
        )
        assert r.status_code == 400

        # --- expired confirmation id ---
        _uc, headers_c = make_user()
        preview_c = add_and_preview(client, headers_c)
        db = SessionLocal()
        try:
            cart = db.scalar(
                select(Cart).where(
                    Cart.user_id == _uc, Cart.status == "open"
                )
            )
            cart.confirmation_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        finally:
            db.close()
        r = client.post(
            "/orders",
            json={"confirmation_id": preview_c["confirmation_id"]},
            headers=headers_c,
        )
        assert r.status_code == 400
        assert "expir" in r.json()["detail"].lower()


def test_mcp_returns_401_without_valid_bearer():
    _uid, headers = make_user()
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "security-test", "version": "0"},
        },
    }
    accept = {"Accept": "application/json, text/event-stream"}
    # 127.0.0.1 base URL: the MCP transport validates the Host header.
    with TestClient(mcp_app, base_url="http://127.0.0.1:8001") as client:
        r = client.post("/mcp", json=init_body, headers=accept)
        assert r.status_code == 401
        r = client.post(
            "/mcp",
            json=init_body,
            headers={**accept, "Authorization": "Bearer not-a-real-token"},
        )
        assert r.status_code == 401
        r = client.post("/mcp", json=init_body, headers={**accept, **headers})
        assert r.status_code == 200, r.text[:300]


def test_env_is_gitignored_and_untracked():
    ignored = subprocess.run(
        ["git", "check-ignore", "-v", ".env"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert ignored.returncode == 0 and ".gitignore" in ignored.stdout
    tracked = subprocess.run(
        ["git", "ls-files", ".env"], cwd=ROOT, capture_output=True, text=True
    )
    assert tracked.stdout.strip() == ""
