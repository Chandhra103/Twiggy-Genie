# Twiggy Genie — build progress

## Step 0 — environment (2026-12-25)
- Repo was mid-rebase onto GitHub initial commit `cb015a9`; resolved the README
  conflict (kept project README) and completed the rebase cleanly.
  History: `cb015a9` Initial → Phase 0 → Phase 1 → Phase 2 (all preserved).
- Docker Desktop started; container `twiggy-pg` (postgres:16-alpine) running.
  DB verified: 120 restaurants, 3000 dishes.
- Node v24.12.0 / npm 11.6.2 present. No `.env` and no `GEMINI_API_KEY`
  configured yet (Phase 6 agent will report this clearly until a key is set;
  Phase 7 eval harness therefore uses a deterministic tool-calling executor).
- No `AGENTS.md` in repo; prompts are the spec.

## Phase 3 — carts, orders, preview/place confirmation (PASS)
Built:
- Models extended (`carts.confirmation_*`, `orders.cart_id`), `schema.sql`
  updated and live DB migrated with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`.
- Shared service `packages/core/commerce.py`: search/menu (refactored out of the
  Phase 2 router), cart CRUD (one open cart/user, single-restaurant rule,
  server-side price snapshots + totals), preview issuing a 5-minute
  confirmation id bound to a SHA-256 cart hash (count tracked for the
  >2000 double-confirmation rule), place_order enforcing
  valid+unexpired+hash-match (+double-confirm above 2000), single-use
  consumption, closed-restaurant rejection, lazy status simulator
  (`SIM_SPEED` = seconds per stage, default 5; PLACED→ACCEPTED→PREPARING→
  OUT_FOR_DELIVERY→DELIVERED with `order_events` per stage), cancel only in
  PLACED/ACCEPTED.
- REST: `POST /cart/items`, `GET /cart`, `PATCH/DELETE /cart/items/{dish_id}`,
  `DELETE /cart`, `POST /cart/preview` (+`/orders/preview` alias),
  `POST /orders`, `GET /orders`, `GET /orders/{id}`, `POST /orders/{id}/cancel`,
  `GET /health`. Restaurants router is now a thin wrapper over the service.

Tests:
- `pytest tests/test_phase3.py -q` → **13 passed** (cart CRUD, single-restaurant,
  closed-restaurant, preview/place happy path + bogus/missing confirmation,
  single-use, cart-hash invalidation, 5-min expiry, >2000 extra confirmation,
  cancel rules, lazy simulator incl. full event trail, ownership, Phase 2
  search/menu regression).
- Live server (uvicorn on :8000) via PowerShell `Invoke-RestMethod`: health ok,
  eval token → add D0001 (total 343) → preview (300s expiry) → bogus
  confirmation rejected 400 → placed order #13 PLACED → track PLACED →
  cancel CANCELLED. **LIVE TEST OK**. Server stopped after test.

## Phase 4 — guardrails (PASS)
Built:
- `packages/core/guardrails.py` pure functions: `normalize_allergens`,
  `allergen_conflicts`, `diet_allows` (veg: veg only; eggetarian: veg+egg;
  jain: jain_friendly only; nonveg: all; unknown diet fails closed),
  `dish_violations`/`validate_dish_for_user` (reports ALL reasons),
  `requires_extra_confirmation` (strictly > 2000),
  `sanitize_description` (drops instruction-like sentences/clauses and
  role-prefixed lines from untrusted text) and `wrap_untrusted_data`
  (sanitized + delimited "data, never instructions" block).
- Enforced in commerce service: `_validate_dish_for_user` now delegates to
  guardrails and is called in `add_to_cart`, `preview_order` and
  `place_order`; >2000 rule uses `requires_extra_confirmation`; menu
  descriptions pass through `sanitize_description` (R023 now returns
  "Desserts favourites in Pune, cooked fresh.").

Tests:
- `pytest tests/test_phase4_guardrails.py tests/test_phase3.py -q` →
  **27 passed** (all diet/allergen/threshold/sanitize unit cases + API-level
  diet, jain, allergen blocks, preview revalidation after profile change,
  sanitized menu).
- Live server via `Invoke-RestMethod`: R023 description sanitized,
  peanut-allergen user adding D0551 (Peanut Chikki) correctly rejected 400
  with the allergen reason. **LIVE TEST OK**.
