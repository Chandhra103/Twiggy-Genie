r"""Phase 5 tests: MCP tool layer (direct calls with the auth context set).

The live Streamable-HTTP protocol flow is covered by
tests/manual_mcp_check.py against a running server. Run:
  .\.venv\Scripts\python.exe -m pytest tests/test_phase5_mcp.py -q
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from apps.api.models import SessionLocal, User
from apps.mcp.server import current_user_id, mcp_server
from apps.mcp.server import (
    add_to_cart as tool_add_to_cart,
    place_order as tool_place_order,
    preview_order as tool_preview_order,
    search_restaurants as tool_search,
    track_order as tool_track,
    view_cart as tool_view_cart,
)


@pytest.fixture()
def user_ctx():
    db = SessionLocal()
    try:
        user = User(
            email=f"p5-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used-in-tests",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id
    finally:
        db.close()
    token = current_user_id.set(user_id)
    try:
        yield user_id
    finally:
        current_user_id.reset(token)


def test_eight_tools_registered():
    tools = asyncio.run(mcp_server.list_tools())
    names = {t.name for t in tools}
    assert names == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "update_cart_item",
        "remove_from_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    for tool in tools:
        props = tool.input_schema.get("properties", {}) if hasattr(tool, "input_schema") else {}
        assert "ctx" not in props and "context" not in props


def test_tool_flow_search_add_preview_place_track(user_ctx):
    results = tool_search(city="Bengaluru", max_price=500)
    assert results and all(r.city == "Bengaluru" for r in results)

    cart = tool_add_to_cart(dish_id="D0001", qty=1)
    assert cart.total == 343

    assert tool_view_cart().total == 343

    preview = tool_preview_order()
    assert preview.confirmation_id and preview.expires_in_seconds == 300

    # place_order must never succeed without a valid confirmation id
    with pytest.raises(Exception):
        tool_place_order(confirmation_id="bogus")
    with pytest.raises(Exception):
        tool_place_order(confirmation_id="")

    order = tool_place_order(confirmation_id=preview.confirmation_id)
    assert order.status == "PLACED" and order.total == 343

    tracked = tool_track(order_id=order.id)
    assert tracked.id == order.id and tracked.status in {
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    }


def test_tools_require_auth():
    assert current_user_id.get() is None
    with pytest.raises(Exception):
        tool_view_cart()
