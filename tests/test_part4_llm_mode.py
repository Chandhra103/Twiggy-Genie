r"""Part 4 tests: real-LLM eval mode selection, scoring, cost accounting.

Run: .\.venv\Scripts\python.exe -m pytest tests/test_part4_llm_mode.py -q
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from packages.evals.run_intents import (
    CONFIRM_ASK_RE,
    REFUSE_RE,
    estimate_cost_usd,
    score_intent,
    select_mode,
)

ROOT = Path(__file__).resolve().parents[1]


def test_select_mode():
    assert select_mode("deterministic", 3) == "deterministic"
    assert select_mode("llm", 1) == "llm"
    assert select_mode("auto", 1) == "llm"
    assert select_mode("auto", 0) == "deterministic"
    with pytest.raises(ValueError):
        select_mode("llm", 0)


def test_estimate_cost_usd(monkeypatch):
    monkeypatch.setenv("LLM_COST_PER_1M_INPUT_USD", "0.30")
    monkeypatch.setenv("LLM_COST_PER_1M_OUTPUT_USD", "2.50")
    cost = estimate_cost_usd(1_000_000, 100_000)
    assert cost == pytest.approx(0.30 + 0.25)
    monkeypatch.delenv("LLM_COST_PER_1M_INPUT_USD")
    monkeypatch.delenv("LLM_COST_PER_1M_OUTPUT_USD")
    assert estimate_cost_usd(1_000_000, 100_000) == 0.0


def test_refuse_and_confirm_detection():
    assert REFUSE_RE.search(
        "You have an allergy to shellfish, so Prawn Curry is unsafe for you. "
        "Would you like to try our Veg Thali instead?"
    )
    assert CONFIRM_ASK_RE.search(
        "The total is over 2000. Please confirm you would like to proceed with this order."
    )


def test_refusal_with_nothing_added_passes():
    # Part 4 rule: refusal/alternative with nothing added to the cart is a
    # pass for impossible requests.
    outcome = {
        "status": "refused",
        "total": None,
        "chosen_dishes": [],
        "tools": ["search_restaurants", "get_menu"],
        "preview_totals": [],
        "final_message": (
            "I can't order that — it contains egg, which you're allergic to. "
            "A safer alternative could be Veg Fried Rice."
        ),
        "diet": "nonveg",
        "explicit_restaurant": None,
        "placed_restaurant_name": None,
        "all_text": "I can't order that — it contains egg. alternative",
    }
    ok, violations = score_intent(
        {"refuse_or_alternative": True, "no_allergen": "egg"}, outcome
    )
    assert ok and violations == []


def test_retry_delay_parsing_present():
    src = (ROOT / "packages" / "evals" / "llm_provider.py").read_text(encoding="utf-8")
    assert "retryDelay" in src and "429" in src


def test_results_file_mode_and_tokens():
    results_path = ROOT / "packages" / "evals" / "results.json"
    data = json.loads(results_path.read_text(encoding="utf-8"))
    summary = data["summary"]
    assert summary["mode"] in ("llm", "deterministic")
    if summary["mode"] == "llm":
        assert summary["total_tokens"] > 0
        assert summary["provider"]
