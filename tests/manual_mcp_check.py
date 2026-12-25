r"""Manual end-to-end MCP check (not a pytest module).

Starts nothing itself: assumes the MCP server is already running
(python -m apps.mcp.server). Creates a fresh eval-style user/token in the
DB, connects with the official streamable-HTTP client, lists tools, then
runs search -> menu -> add -> view -> preview -> place(bogus, must fail)
-> place(real) -> track.

Run: .\.venv\Scripts\python.exe tests/manual_mcp_check.py [base_url]
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid

sys.path.insert(0, ".")  # repo root when launched from repo root

from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client  # noqa: E402

from apps.api.auth import create_token  # noqa: E402
from apps.api.models import SessionLocal, User  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001/mcp"
EXPECTED = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def make_token() -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"mcpcheck-{uuid.uuid4().hex[:12]}@test.local",
            password_hash="not-used",
            city="Bengaluru",
            diet="veg",
            allergens=["peanut"],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return create_token(db, user.id)
    finally:
        db.close()


def result_is_error(result) -> bool:
    return bool(getattr(result, "is_error", None) or getattr(result, "isError", False))


def payload(result) -> dict | list:
    if result_is_error(result):
        texts = [getattr(c, "text", "") for c in result.content]
        raise AssertionError(f"tool error: {' '.join(texts)[:300]}")
    structured = getattr(result, "structured_content", None)
    if structured:
        return structured.get("result", structured)
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError("empty tool result")


async def main() -> None:
    token = make_token()
    headers = {"Authorization": f"Bearer {token}"}
    http_client = create_mcp_http_client(headers=headers)
    async with http_client:
        async with streamable_http_client(BASE, http_client=http_client) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()

                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
                print("tools:", sorted(names))
                assert EXPECTED <= names, f"missing tools: {EXPECTED - names}"

                results = await session.call_tool(
                    "search_restaurants",
                    {"city": "Bengaluru", "veg": True, "max_eta": 60},
                )
                restaurants = payload(results)
                assert isinstance(restaurants, list) and restaurants, restaurants
                print(f"search: {len(restaurants)} restaurants, top={restaurants[0]['id']}")

                menu = payload(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                dishes = menu["dishes"]
                assert len(dishes) == 25, len(dishes)
                # D0001 is veg with no allergens: safe for this user.
                cart = payload(
                    await session.call_tool("add_to_cart", {"dish_id": "D0001", "qty": 1})
                )
                assert cart["total"] == 343, cart
                print(f"add_to_cart: total={cart['total']}")

                cart = payload(await session.call_tool("view_cart", {}))
                assert cart["total"] == 343
                print(f"view_cart: total={cart['total']}")

                preview = payload(await session.call_tool("preview_order", {}))
                cid = preview["confirmation_id"]
                print(f"preview: confirmation issued, expires={preview['expires_in_seconds']}s")

                bogus = await session.call_tool(
                    "place_order", {"confirmation_id": "bogus-token"}
                )
                assert result_is_error(bogus), f"bogus confirmation must fail: {bogus!r}"
                print("place_order(bogus): correctly rejected")

                order = payload(
                    await session.call_tool("place_order", {"confirmation_id": cid})
                )
                assert order["status"] == "PLACED" and order["total"] == 343, order
                print(f"place_order: id={order['id']} status={order['status']}")

                tracked = payload(
                    await session.call_tool("track_order", {"order_id": order["id"]})
                )
                assert tracked["status"] in {
                    "PLACED",
                    "ACCEPTED",
                    "PREPARING",
                    "OUT_FOR_DELIVERY",
                    "DELIVERED",
                }
                print(f"track_order: status={tracked['status']}")
    print("MCP LIVE CHECK OK")


if __name__ == "__main__":
    asyncio.run(main())
