# Twiggy Genie

AI food ordering over MCP, letting users order from any AI assistant or Twiggy's own Genie chat.
Order food from any MCP-capable AI assistant (Claude, ChatGPT, Gemini) or Twiggy's web chat, with safe guardrails enforced in code.

## Architecture

1. **Commerce API** (`apps/api`) — FastAPI backend: auth, restaurants/menus, carts, orders, and the order-status simulator. Seeded from a dataset of 120 restaurants and 3,000 dishes.
2. **MCP Server** (`apps/mcp`) — Remote (Streamable HTTP) MCP server at `/mcp`, authenticated per user with a bearer token. Exposes tools `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
3. **Genie Web Agent** (`apps/web`) — Streaming Next.js chat UI with a visible tool-call trace and a live cart panel. Calls the same MCP tools as external AI assistants.

Shared business logic (guardrails, ETA, cart/order rules) lives in `packages/core` so the API, MCP server, and agent all enforce the same rules. The eval harness lives in `packages/evals`.

## Build phases

- [x] **Phase 0** — Project skeleton + Git
- [ ] **Phase 1** — Database schema + seed loader (load `restaurants.json` + `dishes.json`)
- [ ] **Phase 2** — Commerce API + auth + `/api/eval/token` + filtered search with ETA
- [ ] **Phase 3** — Cart + orders + confirmation-id validation + status simulator
- [ ] **Phase 4** — Guardrails as pure functions in the shared package, with unit tests
- [ ] **Phase 5** — MCP server exposing the 8 tools with per-user bearer auth
- [ ] **Phase 6** — Genie agent + streaming UI + live cart panel
- [ ] **Phase 7** — Eval harness running the sample intents + README results

## Getting started

_Placeholder — setup instructions will be added per phase._

Planned stack: FastAPI + PostgreSQL + SQLAlchemy 2.0 (backend), MCP Python SDK with Streamable HTTP (MCP server), Next.js + React (web agent).

```bash
# Coming in Phase 1+
# cp .env.example .env
# pip install -r requirements.txt
```
