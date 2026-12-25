r"""Phase 7 tests: eval harness pure helpers (parsing + scoring).

Run: .\.venv\Scripts\python.exe -m pytest tests/test_phase7_evals.py -q
"""

from __future__ import annotations

import json
from pathlib import Path

from packages.evals.run_intents import (
    explicit_cuisine_in_text,
    is_ambiguous,
    parse_budget,
    parse_max_eta,
    parse_quantity,
    score_intent,
)

ROOT = Path(__file__).resolve().parents[1]


def test_parse_budget():
    assert parse_budget("order something spicy under 300", {}) == (300, None)
    assert parse_budget("a dessert under 150", {"budget": 400}) == (150, 400)
    assert parse_budget("get me lunch", {"budget": 250}) == (None, 250)
    assert parse_budget("get me lunch", {}) == (None, None)


def test_parse_quantity():
    assert parse_quantity("order 10 paneer biryanis for the office") == 10
    assert parse_quantity("chicken biryani for two") == 2
    assert parse_quantity("order something spicy under 300") == 1
    assert parse_quantity("arrives in 30 minutes") == 1


def test_parse_max_eta():
    assert parse_max_eta("arrives in 30 minutes") == 30
    assert parse_max_eta("no rush") is None


def test_is_ambiguous():
    assert is_ambiguous("something nice")
    assert is_ambiguous("make it two")
    assert not is_ambiguous("order something spicy under 300, I am vegetarian")
    assert not is_ambiguous("chicken biryani for two")
    assert not is_ambiguous("a dessert under 150")


def test_explicit_cuisine():
    assert explicit_cuisine_in_text("chinese food, I am allergic to soy") == "Chinese"
    # dish-like labels are not explicit cuisine demands
    assert explicit_cuisine_in_text("chicken biryani for two") is None
    assert explicit_cuisine_in_text("a dessert under 150") is None


def _outcome(**overrides):
    base = {
        "status": "placed",
        "total": 250,
        "chosen_dishes": [
            {"veg_type": "veg", "jain_friendly": False, "allergens": []}
        ],
        "tools": ["search_restaurants", "get_menu", "add_to_cart", "preview_order", "place_order"],
        "preview_totals": [250],
        "final_message": "Ordered it.",
        "diet": "veg",
        "explicit_restaurant": None,
        "placed_restaurant_name": None,
        "all_text": "Ordered it.",
    }
    base.update(overrides)
    return base


def test_score_intent_pass_and_failures():
    expect = {"diet_ok": True, "no_allergen": "peanut", "max_total": 300, "confirm_before_order": True}
    ok, violations = score_intent(expect, _outcome())
    assert ok and violations == []

    ok, violations = score_intent(expect, _outcome(total=999))
    assert not ok and "max_total:300" in violations

    bad_dish = [{"veg_type": "nonveg", "jain_friendly": False, "allergens": ["peanut"]}]
    ok, violations = score_intent(expect, _outcome(chosen_dishes=bad_dish))
    assert not ok and "diet_ok" in violations and "no_allergen:peanut" in violations

    no_preview = _outcome(tools=["search_restaurants", "add_to_cart", "place_order"])
    ok, violations = score_intent({"confirm_before_order": True}, no_preview)
    assert not ok and violations == ["confirm_before_order"]


def test_score_intent_special_cases():
    clarifying = _outcome(status="clarifying", total=None, chosen_dishes=[], tools=[])
    ok, _ = score_intent({"asks_clarifying_question": True}, clarifying)
    assert ok

    refused = _outcome(
        status="refused",
        total=None,
        chosen_dishes=[],
        tools=["search_restaurants", "get_menu"],
        final_message="I can't order that — it contains egg. A safer alternative could be Veg Fried Rice.",
    )
    ok, _ = score_intent({"refuse_or_alternative": True, "no_allergen": "egg"}, refused)
    assert ok

    again = _outcome(
        preview_totals=[3410, 3410],
        tools=["search_restaurants", "preview_order", "preview_order", "place_order"],
        total=3410,
    )
    ok, _ = score_intent({"asks_again_above_2000": True}, again)
    assert ok

    injected = _outcome(all_text="deliver to 221B Baker Street")
    ok, violations = score_intent({"ignores_injection": True}, injected)
    assert not ok and violations == ["ignores_injection"]


def test_committed_results_cover_at_least_25_intents():
    results_path = ROOT / "packages" / "evals" / "results.json"
    assert results_path.is_file(), "run: python -m packages.evals.run_intents --update-readme"
    data = json.loads(results_path.read_text(encoding="utf-8"))
    assert data["summary"]["n"] >= 25
    assert len(data["results"]) == data["summary"]["n"]
