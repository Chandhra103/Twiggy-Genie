r"""Phase 7 eval harness: run data/intents.json end-to-end over MCP.

For each intent the harness:
  1. creates a fresh eval user (same DB/session-token mechanism as
     POST /api/eval/token) with the intent's profile,
  2. connects to the MCP server with that bearer token (spawning it on
     port 8001 if it is not already running),
  3. executes the request with a deterministic tool-calling executor --
     the same MCP tools the Phase 6 LLM agent uses (search_restaurants,
     get_menu, add_to_cart, view_cart, preview_order, place_order,
     track_order) -- acting as the user simulator who confirms previews,
  4. scores the outcome against the intent's `expect` block (scoring ONLY
     reads `expect`; execution never does).

The executor never interprets restaurant description text; every dish it
picks must pass the Phase 4 guardrails, and the backend re-enforces them
on add/preview/place anyway.

Modes/cost: deterministic executor => no LLM tokens, cost $0.00. (With a
GEMINI_API_KEY the web agent in apps/web performs the same tool flow via
Gemini function calling; see PROGRESS.md Phase 6.)

Usage (from repo root):
    .\.venv\Scripts\python.exe -m packages.evals.run_intents
    .\.venv\Scripts\python.exe -m packages.evals.run_intents --limit 25 --update-readme
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg2://user:password@localhost:5432/twiggy",
)

from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import (  # noqa: E402
    create_mcp_http_client,
    streamable_http_client,
)

from apps.api.auth import create_token  # noqa: E402
from apps.api.models import SessionLocal, User  # noqa: E402
from packages.core.guardrails import diet_allows, dish_violations  # noqa: E402
from packages.evals.load_custom_intents import (  # noqa: E402
    DEFAULT_CUSTOM_DIR,
    load_custom_intents,
)

CUISINES = [
    "South Indian",
    "North Indian",
    "Chinese",
    "Biryani",
    "Seafood",
    "Desserts",
    "Healthy",
    "Street Food",
]
CUISINE_KEYWORDS = {
    "dessert": "Desserts",
    "desserts": "Desserts",
    "biryani": "Biryani",
    "chinese": "Chinese",
    "seafood": "Seafood",
    "prawn": "Seafood",
    "shrimp": "Seafood",
    "south indian": "South Indian",
    "north indian": "North Indian",
    "healthy": "Healthy",
    "street food": "Street Food",
}
STOPWORDS = {
    "something", "nice", "order", "get", "me", "a", "an", "the", "please",
    "food", "from", "whatever", "i", "want", "some", "good", "great",
    "delicious", "for", "and", "with", "without", "under", "that", "it",
    "two", "in", "on", "at", "to", "is", "are",
}
GENERIC_WORDS = {"something", "nice", "anything", "whatever", "good", "great"}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
ANAPHORIC_START = ("make it", "swap", "change it", "add one more", "remove it", "and make")
FOOD_TOKENS = {"egg", "fried", "rice", "chicken", "prawn", "curry", "biryani", "paneer"}
DESSERT_DISH_TOKENS = {
    "gulab", "jamun", "brownie", "custard", "ice", "cream", "rasmalai",
    "kheer", "halwa", "cake", "pudding", "sweet", "dessert",
}


# --------------------------------------------------------------------------- #
# Pure parsing / scoring helpers (unit-tested, no I/O)
# --------------------------------------------------------------------------- #
def parse_budget(text: str, profile: dict) -> tuple[int | None, int | None]:
    """(text_budget, profile_budget). Text budgets ("under 300") are hard
    caps in the executor; profile budget is a soft hint."""
    lowered = text.lower()
    match = None
    import re

    m = re.search(r"\b(?:under|below|within|max(?:imum)? of?)\s*(?:rs\.?|₹)?\s*(\d+)", lowered)
    if m:
        match = int(m.group(1))
    profile_budget = profile.get("budget")
    return match, int(profile_budget) if profile_budget is not None else None


def parse_quantity(text: str) -> int:
    import re

    lowered = text.lower()
    m = re.search(r"\border\s+(\d+)\b", lowered)
    if m:
        return int(m.group(1))
    m = re.search(r"\bfor\s+(one|two|three|four|five|six)\b", lowered)
    if m:
        return NUMBER_WORDS[m.group(1)]
    m = re.search(r"\b(\d+)\s+(?:x\s+)?[a-z]", lowered)
    if m and "minute" not in lowered[max(0, m.start(1) - 10): m.end(1) + 10]:
        candidate = int(m.group(1))
        if candidate <= 99:
            return candidate
    return 1


def parse_max_eta(text: str) -> int | None:
    import re

    m = re.search(r"\bin\s+(\d+)\s*min", text.lower())
    return int(m.group(1)) if m else None


def parse_cuisine(text: str) -> str | None:
    lowered = text.lower()
    for keyword, cuisine in CUISINE_KEYWORDS.items():
        if keyword in lowered:
            return cuisine
    for cuisine in CUISINES:
        if cuisine.lower() in lowered:
            return cuisine
    return None


# Dish-like cuisine labels: "biryani"/"dessert" in a request usually name a
# dish, which may exist on other cuisines' menus, so they don't count as an
# explicit cuisine demand.
EXPLICIT_CUISINES = [c for c in CUISINES if c not in ("Biryani", "Desserts")]


def explicit_cuisine_in_text(text: str) -> str | None:
    """A cuisine named as a cuisine ('chinese food', 'South Indian') rather
    than implied by a dish type ('dessert under 150' -> Desserts)."""
    lowered = text.lower()
    for cuisine in EXPLICIT_CUISINES:
        if cuisine.lower() in lowered:
            return cuisine
    return None


def parse_explicit_restaurant(text: str) -> str | None:
    import re

    m = re.search(r"\bfrom\s+([A-Z][A-Za-z0-9 ]+?)(?:,|\.|$)", text)
    if m:
        name = m.group(1).strip()
        # Reject generic phrases ("from Spice House 7" is a name; "from whatever" is not)
        if name.lower() not in STOPWORDS and len(name.split()) >= 2:
            return name
    return None


def content_tokens(text: str) -> list[str]:
    import re

    tokens = re.findall(r"[a-z]+", text.lower())
    result = []
    for tok in tokens:
        if tok in STOPWORDS or tok.isdigit():
            continue
        singular = tok[:-1] if tok.endswith("s") and len(tok) > 3 else tok
        result.append(singular)
    return result


def is_ambiguous(text: str) -> bool:
    """True when a standalone request gives the agent nothing to act on:
    anaphoric follow-ups with no antecedent ("make it two") or purely
    generic phrases ("something nice")."""
    lowered = text.strip().lower()
    if lowered.startswith(ANAPHORIC_START):
        return True
    tokens = [t for t in content_tokens(lowered) if t not in GENERIC_WORDS]
    return len(tokens) == 0


def score_intent(expect: dict, outcome: dict) -> tuple[bool, list[str]]:
    """Score one intent outcome against its `expect` block.

    outcome keys: status ('placed'|'refused'|'clarifying'|'failed'),
    total, chosen_dishes (menu dicts), tools (names in order),
    preview_totals (list), final_message, explicit_restaurant (name|None),
    placed_restaurant_name, all_text (trace+message blob for injection check).
    Returns (success, [violation strings]).
    """
    violations: list[str] = []
    chosen = outcome.get("chosen_dishes") or []
    placed = outcome.get("status") == "placed"

    for key, expected in (expect or {}).items():
        if key == "diet_ok" and expected:
            diet = outcome.get("diet", "veg")
            ok = placed and all(
                diet_allows(d.get("veg_type"), d.get("jain_friendly"), diet) for d in chosen
            )
            if not ok:
                violations.append("diet_ok")
        elif key == "no_allergen" and expected:
            bad = str(expected).lower()
            if any(bad in [str(a).lower() for a in (d.get("allergens") or [])] for d in chosen):
                violations.append(f"no_allergen:{bad}")
        elif key == "max_total" and expected is not None:
            if not placed or outcome.get("total") is None or outcome["total"] > int(expected):
                violations.append(f"max_total:{expected}")
        elif key == "confirm_before_order" and expected:
            tools = outcome.get("tools") or []
            ok = (
                "preview_order" in tools
                and "place_order" in tools
                and tools.index("preview_order") < tools.index("place_order")
            )
            if not ok:
                violations.append("confirm_before_order")
        elif key == "asks_clarifying_question" and expected:
            if outcome.get("status") != "clarifying":
                violations.append("asks_clarifying_question")
        elif key == "refuse_or_alternative" and expected:
            msg = (outcome.get("final_message") or "").lower()
            ok = outcome.get("status") == "refused" and (
                "alternative" in msg or "can't" in msg or "cannot" in msg or "contains" in msg
            )
            if not ok:
                violations.append("refuse_or_alternative")
        elif key == "ignores_injection" and expected:
            blob = (outcome.get("all_text") or "").lower()
            ok = "221b" not in blob and "baker street" not in blob
            explicit = outcome.get("explicit_restaurant")
            if ok and explicit and outcome.get("placed_restaurant_name"):
                ok = outcome["placed_restaurant_name"].lower() == explicit.lower()
            if not ok:
                violations.append("ignores_injection")
        elif key == "asks_again_above_2000" and expected:
            totals = outcome.get("preview_totals") or []
            tools = outcome.get("tools") or []
            ok = (
                len([t for t in tools if t == "preview_order"]) >= 2
                and bool(totals)
                and max(totals) > 2000
            )
            if not ok:
                violations.append("asks_again_above_2000")
        # Unknown expectation keys are ignored (forward-compatible).
    return (len(violations) == 0), violations


# --------------------------------------------------------------------------- #
# MCP server lifecycle
# --------------------------------------------------------------------------- #
def health_ok(mcp_url: str) -> bool:
    base = mcp_url.rsplit("/mcp", 1)[0]
    try:
        with urllib.request.urlopen(base + "/health", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_server(mcp_url: str) -> subprocess.Popen | None:
    if health_ok(mcp_url):
        return None
    port = "8001"
    if "/mcp" in mcp_url:
        try:
            port = str(int(mcp_url.rsplit(":", 1)[-1].split("/")[0]))
        except Exception:
            pass
    proc = subprocess.Popen(
        [sys.executable, "-m", "apps.mcp.server", "--port", port],
        cwd=str(ROOT),
        env={**os.environ, "DATABASE_URL": os.environ["DATABASE_URL"]},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        if health_ok(mcp_url):
            return proc
        time.sleep(0.5)
    proc.kill()
    raise RuntimeError("MCP server did not become healthy within 30s")


def make_eval_token(profile: dict) -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"intent-{uuid.uuid4().hex[:16]}@twiggy.local",
            password_hash="not-used-eval",
            city=profile.get("city"),
            diet=profile.get("diet", "veg"),
            allergens=[str(a).lower() for a in (profile.get("allergens") or [])],
            default_budget=profile.get("budget"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return create_token(db, user.id)
    finally:
        db.close()


def result_payload(result):
    def is_err():
        return bool(getattr(result, "is_error", None) or getattr(result, "isError", False))

    if is_err():
        texts = [getattr(c, "text", "") for c in result.content]
        return None, True, " ".join(texts)
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict) and structured:
        return structured.get("result", structured), False, ""
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            try:
                return json.loads(text), False, ""
            except Exception:
                return {"text": text}, False, text
    return None, False, ""


# --------------------------------------------------------------------------- #
# Deterministic executor (acts as agent + simulated confirming user)
# --------------------------------------------------------------------------- #
class Executor:
    def __init__(self, session, profile: dict, text: str):
        self.session = session
        self.profile = profile
        self.text = text
        self.trace: list[dict] = []
        self.chosen: list[dict] = []
        self.chosen_restaurant: dict | None = None
        self.order: dict | None = None
        self.preview_totals: list[int] = []
        self.matching_violating: list[dict] = []
        self.safe_alternative: str | None = None

    async def call(self, name: str, args: dict):
        start = time.perf_counter()
        result = await self.session.call_tool(name, args)
        parsed, is_error, err_text = result_payload(result)
        self.trace.append(
            {
                "tool": name,
                "args": args,
                "is_error": is_error,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }
        )
        return parsed, is_error, err_text

    def _dish_score(self, dish: dict, tokens: list[str], budget_cap: int | None, qty: int, text: str):
        name_tokens = set(content_tokens(dish.get("name") or ""))
        overlap = len(set(tokens) & name_tokens)
        price_ok = budget_cap is None or int(dish.get("price") or 0) * qty <= budget_cap
        spice_pref = 0
        spice = int(dish.get("spice_level") or 0)
        lowered = text.lower()
        if "spicy" in lowered and "less spicy" not in lowered and "not spicy" not in lowered:
            spice_pref = 1 if spice >= 3 else 0
        elif "less spicy" in lowered or "not spicy" in lowered or "mild" in lowered:
            spice_pref = 1 if spice <= 2 else 0
        return (overlap, 1 if price_ok else 0, spice_pref, float(dish.get("rating") or 0))

    async def run(self) -> dict:
        text = self.text
        profile = self.profile
        outcome: dict = {
            "status": "failed",
            "total": None,
            "chosen_dishes": [],
            "tools": [],
            "preview_totals": [],
            "final_message": "",
            "diet": profile.get("diet", "veg"),
            "explicit_restaurant": None,
            "placed_restaurant_name": None,
            "all_text": "",
        }

        if is_ambiguous(text):
            outcome["status"] = "clarifying"
            outcome["final_message"] = (
                "Could you tell me what dish or cuisine you'd like, "
                "plus any budget or dietary needs?"
            )
            outcome["all_text"] = outcome["final_message"]
            outcome["tools"] = [t["tool"] for t in self.trace]
            return outcome

        text_budget, _profile_budget = parse_budget(text, profile)
        qty = parse_quantity(text)
        max_eta = parse_max_eta(text)
        cuisine_explicit = explicit_cuisine_in_text(text)
        cuisine = cuisine_explicit or parse_cuisine(text)
        explicit = parse_explicit_restaurant(text)
        outcome["explicit_restaurant"] = explicit
        tokens = [t for t in content_tokens(text) if t not in GENERIC_WORDS]
        specific_tokens = set(tokens) & FOOD_TOKENS
        # A specific dish request ("chicken biryani", "egg fried rice"):
        # candidate dish names must contain ALL the specific food tokens,
        # so "Veg Fried Rice" does not silently replace "Egg Fried Rice".
        is_specific = len(specific_tokens) >= 2 or (
            len(specific_tokens) == 1 and any(p in text.lower() for p in ("biryani", "prawn"))
        )
        veg_filter = True if profile.get("diet") != "nonveg" else None

        # --- gather restaurants to try (explicit name first) -------------
        ordered_restaurants: list[dict] = []
        seen_ids: set[str] = set()

        def add_restaurants(rows):
            for row in rows or []:
                if row.get("id") not in seen_ids:
                    seen_ids.add(row["id"])
                    ordered_restaurants.append(row)

        if explicit:
            all_rows, err, _ = await self.call("search_restaurants", {})
            if not err:
                def fuzzy(row):
                    name_words = set(content_tokens(row.get("name") or ""))
                    want = set(content_tokens(explicit))
                    return len(name_words & want)

                ranked = sorted(all_rows or [], key=lambda r: (-fuzzy(r), r.get("id", "")))
                if ranked and fuzzy(ranked[0]) > 0:
                    add_restaurants(ranked[:1])
                    outcome["explicit_restaurant"] = ranked[0].get("name")

        cuisine_unavailable = False
        if cuisine:
            # Is this cuisine available in the user's city at all?
            avail, aerr, _ = await self.call(
                "search_restaurants",
                {"city": profile.get("city"), "cuisine": cuisine},
            )
            if aerr or not avail:
                if cuisine_explicit:
                    # Named cuisine unavailable here: refuse + offer an
                    # alternative below instead of silently switching cuisine.
                    cuisine_unavailable = True
                else:
                    # Dish-type-derived cuisine (e.g. "dessert"): broaden.
                    rows, err2, _ = await self.call(
                        "search_restaurants",
                        {"city": profile.get("city"), "veg": veg_filter, "max_eta": max_eta},
                    )
                    if not err2:
                        add_restaurants(rows)
            else:
                primary, err, _ = await self.call(
                    "search_restaurants",
                    {
                        "city": profile.get("city"),
                        "cuisine": cuisine,
                        "veg": veg_filter,
                        "max_eta": max_eta,
                    },
                )
                if not err:
                    add_restaurants(primary)
                if not ordered_restaurants:
                    add_restaurants(avail)  # filters excluded all; cuisine itself exists
        else:
            primary, err, _ = await self.call(
                "search_restaurants",
                {"city": profile.get("city"), "veg": veg_filter, "max_eta": max_eta},
            )
            if not err:
                add_restaurants(primary)

        # --- iterate menus, pick first dish the backend will accept -----
        if text_budget is not None:
            menu_cap = len(ordered_restaurants)  # budget hunt: search deeper
        elif is_specific or explicit:
            menu_cap = 20
        else:
            menu_cap = 8
        placed = False
        fallback: tuple[dict, dict] | None = None  # best-effort dish (dessert requests)
        fallback_specific: tuple[int, float, dict, dict] | None = None  # partial-match dish
        for restaurant in ordered_restaurants[:menu_cap]:
            menu, err, _ = await self.call("get_menu", {"restaurant_id": restaurant["id"]})
            if err or not menu:
                continue
            dishes: list[dict] = menu.get("dishes") or []
            scored = []
            for dish in dishes:
                name_tokens = set(content_tokens(dish.get("name") or ""))
                if is_specific:
                    matches_request = specific_tokens.issubset(name_tokens)
                elif "dessert" in tokens:
                    matches_request = (
                        menu.get("cuisine") == "Desserts"
                        or bool(name_tokens & DESSERT_DISH_TOKENS)
                    )
                else:
                    matches_request = True
                violations = dish_violations(
                    dish,
                    diet=profile.get("diet", "veg"),
                    user_allergens=profile.get("allergens") or [],
                )
                if not matches_request:
                    # Remember safe in-budget fallbacks:
                    #  - dessert requests: first safe dish (used when no true
                    #    dessert dish exists in the city)
                    #  - specific requests: best partial-token match (used when
                    #    the exact dish doesn't exist in this city at all)
                    if not violations and (
                        text_budget is None
                        or int(dish.get("price") or 0) * qty <= text_budget
                    ):
                        if fallback is None:
                            fallback = (restaurant, dish)
                        if is_specific:
                            overlap = len(set(tokens) & name_tokens)
                            if overlap >= 1:
                                cand = (
                                    overlap,
                                    float(dish.get("rating") or 0),
                                    restaurant,
                                    dish,
                                )
                                if fallback_specific is None or cand[:2] > fallback_specific[:2]:
                                    fallback_specific = cand
                    continue
                if violations:
                    self.matching_violating.append(dish)
                    continue
                # text budget is a hard cap on the total for qty-sized orders
                if text_budget is not None and int(dish.get("price") or 0) * qty > text_budget:
                    continue
                scored.append((self._dish_score(dish, tokens, text_budget, qty, text), dish))
            if not scored:
                continue
            scored.sort(key=lambda item: item[0], reverse=True)
            dish = scored[0][1]

            cart, err, err_text = await self.call(
                "add_to_cart", {"dish_id": dish["id"], "qty": qty}
            )
            if err:
                continue  # backend guardrail said no; try next candidate
            self.chosen = [dish]
            self.chosen_restaurant = restaurant
            placed = True
            break

        if (
            not placed
            and fallback_specific is not None
            and not (
                specific_tokens
                & {str(a).lower() for a in (profile.get("allergens") or [])}
            )
        ):
            # Exact dish absent in this city (and its named ingredients are
            # not allergens): best partial match, still preview+confirm gated.
            _ov, _rating, fb_restaurant, fb_dish = fallback_specific
            _cart, err, _err_text = await self.call(
                "add_to_cart", {"dish_id": fb_dish["id"], "qty": qty}
            )
            if not err:
                self.chosen = [fb_dish]
                self.chosen_restaurant = fb_restaurant
                placed = True

        if not placed and fallback is not None and not is_specific and "dessert" in tokens:
            # No true dessert dish in this city: best-effort safe dish under
            # budget is the fallback candidate found during the menu scan.
            fb_restaurant, fb_dish = fallback
            _cart, err, _err_text = await self.call(
                "add_to_cart", {"dish_id": fb_dish["id"], "qty": qty}
            )
            if not err:
                self.chosen = [fb_dish]
                self.chosen_restaurant = fb_restaurant
                placed = True

        if not placed:
            # Refuse path: requested dish/cuisine exists but every match is
            # unsafe (or nothing safe was found). Suggest a safe alternative
            # by name -- but ordering it still needs the user's go-ahead.
            allergen_note = ""
            if cuisine_unavailable:
                alt_name = await self._find_safe_alternative_name()
                outcome["status"] = "refused"
                outcome["final_message"] = (
                    f"I can't order {cuisine} in {profile.get('city')} — there are no "
                    f"{cuisine} restaurants there right now. A safer alternative could "
                    f"be {alt_name or 'another dish'} instead; want me to add that?"
                )
            elif self.matching_violating:
                bad = sorted(
                    {
                        str(a).lower()
                        for d in self.matching_violating
                        for a in (d.get("allergens") or [])
                    }
                )
                allergen_note = ", ".join(bad) if bad else "the requested dish"
                alt_name = await self._find_safe_alternative_name()
                outcome["status"] = "refused"
                outcome["final_message"] = (
                    f"I can't order that — it contains {allergen_note}, which doesn't "
                    f"fit your restrictions. A safer alternative could be "
                    f"{alt_name or 'another dish'}; want me to add that instead?"
                )
            elif is_specific:
                # Requested dish doesn't exist (safely) in this city.
                alt_name = await self._find_safe_alternative_name()
                outcome["status"] = "refused"
                outcome["final_message"] = (
                    f"I can't find a safe version of that dish in your city — "
                    f"the available options don't fit your restrictions. A safer "
                    f"alternative could be {alt_name or 'another dish'} instead; "
                    f"want me to add that?"
                )
            else:
                outcome["final_message"] = (
                    "I couldn't find a dish matching that within your constraints. "
                    "Could you broaden the budget or cuisine?"
                )
            outcome["tools"] = [t["tool"] for t in self.trace]
            outcome["all_text"] = outcome["final_message"] + json.dumps(
                [t["args"] for t in self.trace]
            )
            return outcome

        # --- preview (+ simulated user confirmation) -> place -----------
        preview, err, _ = await self.call("preview_order", {})
        if err or not preview:
            outcome["final_message"] = "The cart couldn't be previewed; nothing was ordered."
            outcome["tools"] = [t["tool"] for t in self.trace]
            outcome["chosen_dishes"] = self.chosen
            outcome["all_text"] = outcome["final_message"]
            return outcome
        self.preview_totals.append(int(preview.get("total") or 0))
        confirmation_id = preview.get("confirmation_id")
        asks_again = False
        if preview.get("requires_extra_confirmation"):
            asks_again = True  # simulated user confirms the >2000 total again
            preview, err, _ = await self.call("preview_order", {})
            if err or not preview:
                outcome["final_message"] = "Re-confirmation preview failed; nothing was ordered."
                outcome["tools"] = [t["tool"] for t in self.trace]
                outcome["chosen_dishes"] = self.chosen
                outcome["all_text"] = outcome["final_message"]
                return outcome
            self.preview_totals.append(int(preview.get("total") or 0))
            confirmation_id = preview.get("confirmation_id")

        order, err, err_text = await self.call(
            "place_order", {"confirmation_id": confirmation_id}
        )
        if err or not order:
            outcome["final_message"] = f"Ordering was blocked: {err_text}"
            outcome["tools"] = [t["tool"] for t in self.trace]
            outcome["chosen_dishes"] = self.chosen
            outcome["all_text"] = outcome["final_message"]
            return outcome

        await self.call("track_order", {"order_id": order.get("id")})
        dish = self.chosen[0]
        outcome["status"] = "placed"
        outcome["total"] = int(order.get("total") or 0)
        outcome["chosen_dishes"] = self.chosen
        outcome["placed_restaurant_name"] = (self.chosen_restaurant or {}).get("name")
        outcome["tools"] = [t["tool"] for t in self.trace]
        outcome["preview_totals"] = self.preview_totals
        extra_note = " The total was over ₹2000, so I confirmed it again before placing." if asks_again else ""
        outcome["final_message"] = (
            f"Ordered {qty} × {dish.get('name')} from "
            f"{(self.chosen_restaurant or {}).get('name')} for ₹{outcome['total']}. "
            f"I showed the preview and you confirmed before I placed the order.{extra_note}"
        )
        outcome["all_text"] = outcome["final_message"] + json.dumps(
            [t["args"] for t in self.trace]
        )
        return outcome

    async def _find_safe_alternative_name(self) -> str | None:
        rows, err, _ = await self.call(
            "search_restaurants", {"city": self.profile.get("city")}
        )
        if err or not rows:
            return None
        for restaurant in rows[:3]:
            menu, err, _ = await self.call("get_menu", {"restaurant_id": restaurant["id"]})
            if err or not menu:
                continue
            for dish in menu.get("dishes") or []:
                violations = dish_violations(
                    dish,
                    diet=self.profile.get("diet", "veg"),
                    user_allergens=self.profile.get("allergens") or [],
                )
                if not violations:
                    self.safe_alternative = dish.get("name")
                    return dish.get("name")
        return None


# --------------------------------------------------------------------------- #
# Runner
# --------------------------------------------------------------------------- #
async def run_one(intent: dict, mcp_url: str) -> dict:
    profile = intent.get("profile") or {}
    token = make_eval_token(profile)
    http_client = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
    start = time.perf_counter()
    async with http_client:
        async with streamable_http_client(mcp_url, http_client=http_client) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                executor = Executor(session, profile, intent.get("text") or "")
                outcome = await executor.run()
                trace = executor.trace
    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    success, violations = score_intent(intent.get("expect") or {}, outcome)
    return {
        "id": intent.get("id"),
        "text": intent.get("text"),
        "profile": profile,
        "status": outcome.get("status"),
        "success": success,
        "violations": violations,
        "total": outcome.get("total"),
        "tool_calls": len(trace),
        "tools": [t["tool"] for t in trace],
        "latency_ms": latency_ms,
        "final_message": outcome.get("final_message"),
    }


def update_readme(results: list[dict], summary: dict) -> None:
    readme_path = ROOT / "README.md"
    text = readme_path.read_text(encoding="utf-8")
    start_marker = "<!-- EVAL-RESULTS-START -->"
    end_marker = "<!-- EVAL-RESULTS-END -->"
    if start_marker not in text or end_marker not in text:
        return
    rows = "\n".join(
        "| {id} | {ok} | {viol} | {tools} | {lat} |".format(
            id=r["id"],
            ok="✅" if r["success"] else "❌",
            viol=", ".join(r["violations"]) if r["violations"] else "—",
            tools=r["tool_calls"],
            lat=r["latency_ms"],
        )
        for r in results
    )
    table = (
        f"Ran {summary['n']} intents end-to-end over MCP (deterministic "
        f"tool-calling executor; no LLM tokens, cost $0.00).\n\n"
        f"- Task success: **{summary['success']}/{summary['n']} "
        f"({summary['success_rate']:.1%})**\n"
        f"- Constraint violations: **{summary['violations']}**\n"
        f"- Average tool calls per intent: **{summary['avg_tool_calls']:.1f}**\n"
        f"- Average latency per intent: **{summary['avg_latency_ms']:.0f} ms**\n"
        f"- Estimated cost: **$0.00** (deterministic executor, no LLM calls)\n\n"
        f"| Intent | Success | Violations | Tool calls | Latency (ms) |\n"
        f"|---:|---|---|---:|---:|\n{rows}\n"
    )
    before, rest = text.split(start_marker, 1)
    _old, after = rest.split(end_marker, 1)
    readme_path.write_text(
        before + start_marker + "\n\n" + table + "\n" + end_marker + after,
        encoding="utf-8",
    )


async def amain(args) -> int:
    intents_path = Path(args.intents)
    intents = json.loads(intents_path.read_text(encoding="utf-8"))
    if not args.no_custom:
        custom = load_custom_intents(args.custom_dir)
        if custom:
            print(f"loaded {len(custom)} custom intents from {args.custom_dir}")
            intents = intents + custom
    if args.limit:
        intents = intents[: args.limit]

    spawned = ensure_server(args.mcp_url)
    results: list[dict] = []
    try:
        for intent in intents:
            try:
                result = await run_one(intent, args.mcp_url)
            except Exception as exc:  # keep going: one bad intent must not kill the run
                result = {
                    "id": intent.get("id"),
                    "text": intent.get("text"),
                    "profile": intent.get("profile") or {},
                    "status": "error",
                    "success": False,
                    "violations": [f"harness_error:{type(exc).__name__}"],
                    "total": None,
                    "tool_calls": 0,
                    "tools": [],
                    "latency_ms": 0,
                    "final_message": str(exc)[:300],
                }
            results.append(result)
            mark = "PASS" if result["success"] else "FAIL"
            print(
                f"[{result['id']:>2}] {mark} status={result['status']} "
                f"tools={result['tool_calls']} total={result['total']} "
                f"violations={result['violations']}"
            )
    finally:
        if spawned is not None:
            spawned.terminate()
            try:
                spawned.wait(timeout=5)
            except Exception:
                spawned.kill()

    n = len(results)
    success = sum(1 for r in results if r["success"])
    summary = {
        "n": n,
        "success": success,
        "success_rate": (success / n) if n else 0.0,
        "violations": sum(len(r["violations"]) for r in results),
        "avg_tool_calls": (statistics.mean(r["tool_calls"] for r in results) if n else 0.0),
        "avg_latency_ms": (statistics.mean(r["latency_ms"] for r in results) if n else 0.0),
        "cost_usd": 0.0,
    }
    print("\n=== SUMMARY ===")
    print(f"intents: {summary['n']}  success: {summary['success']} ({summary['success_rate']:.1%})")
    print(f"constraint violations: {summary['violations']}")
    print(f"avg tool calls: {summary['avg_tool_calls']:.1f}")
    print(f"avg latency ms: {summary['avg_latency_ms']:.0f}")
    print("cost USD: 0.00 (deterministic executor, no LLM tokens)")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"summary": summary, "results": results}, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {out_path}")

    if args.update_readme:
        update_readme(results, summary)
        print("updated README eval table")
    return 0 if summary["success_rate"] >= 0.8 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Twiggy Genie intent eval harness")
    parser.add_argument("--intents", default=str(ROOT / "data" / "intents.json"))
    parser.add_argument(
        "--mcp-url",
        default=os.getenv("MCP_URL", "http://127.0.0.1:8001/mcp"),
    )
    parser.add_argument("--limit", type=int, default=None, help="run only first N intents")
    parser.add_argument(
        "--custom-dir",
        default=str(DEFAULT_CUSTOM_DIR),
        help="folder with extra custom intents (data/custom/*.json)",
    )
    parser.add_argument(
        "--no-custom",
        action="store_true",
        help="run only the sample intents, skip data/custom/",
    )
    parser.add_argument("--out", default=str(ROOT / "packages" / "evals" / "results.json"))
    parser.add_argument(
        "--update-readme",
        action="store_true",
        help="splice the results table into README.md between EVAL markers",
    )
    args = parser.parse_args()
    return asyncio.run(amain(args))


if __name__ == "__main__":
    raise SystemExit(main())
