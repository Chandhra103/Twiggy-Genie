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
- [x] **Phase 1** — Database schema + seed loader (load `restaurants.json` + `dishes.json`)
- [x] **Phase 2** — Commerce API + auth + `/api/eval/token` + filtered search with ETA
- [x] **Phase 3** — Cart + orders + confirmation-id validation + status simulator
- [x] **Phase 4** — Guardrails as pure functions in the shared package, with unit tests
- [x] **Phase 5** — MCP server exposing the 8 tools with per-user bearer auth
- [x] **Phase 6** — Genie agent + streaming UI + live cart panel
- [x] **Phase 7** — Eval harness running the sample intents + README results

Stack: FastAPI + PostgreSQL + SQLAlchemy 2.0 (backend), official MCP Python SDK
with Streamable HTTP (MCP server), Next.js + React (web agent), shared logic in
`packages/core` (ETA, guardrails, commerce service).

## Evaluation results

<!-- EVAL-RESULTS-START -->

Ran 41 intents end-to-end over MCP (deterministic tool-calling executor; no LLM tokens, cost $0.00).

- Task success: **40/41 (97.6%)**
- Constraint violations: **1**
- Average tool calls per intent: **10.0**
- Average latency per intent: **544 ms**
- Estimated cost: **$0.00** (deterministic executor, no LLM calls)

| Intent | Success | Violations | Tool calls | Latency (ms) |
|---:|---|---|---:|---:|
| 1 | ✅ | — | 6 | 755.2 |
| 2 | ✅ | — | 7 | 476.8 |
| 3 | ✅ | — | 8 | 409.1 |
| 4 | ✅ | — | 0 | 17.1 |
| 5 | ✅ | — | 27 | 1182.1 |
| 6 | ✅ | — | 7 | 706.4 |
| 7 | ✅ | — | 6 | 477.8 |
| 8 | ✅ | — | 7 | 493.6 |
| 9 | ✅ | — | 8 | 503.6 |
| 10 | ✅ | — | 3 | 226.5 |
| 11 | ✅ | — | 0 | 23.1 |
| 12 | ✅ | — | 23 | 928.8 |
| 13 | ✅ | — | 7 | 493.4 |
| 14 | ✅ | — | 6 | 472.9 |
| 15 | ✅ | — | 26 | 1156.4 |
| 16 | ✅ | — | 8 | 532.0 |
| 17 | ✅ | — | 9 | 460.4 |
| 18 | ✅ | — | 0 | 18.3 |
| 19 | ✅ | — | 23 | 958.1 |
| 20 | ✅ | — | 26 | 1166.4 |
| 21 | ✅ | — | 6 | 460.4 |
| 22 | ✅ | — | 7 | 471.2 |
| 23 | ✅ | — | 6 | 432.0 |
| 24 | ✅ | — | 5 | 306.2 |
| 25 | ✅ | — | 0 | 25.0 |
| 26 | ✅ | — | 23 | 958.7 |
| 27 | ✅ | — | 7 | 502.9 |
| 28 | ✅ | — | 7 | 460.1 |
| 29 | ✅ | — | 26 | 1123.7 |
| 30 | ✅ | — | 6 | 456.7 |
| 31 | ✅ | — | 8 | 425.0 |
| 32 | ✅ | — | 0 | 18.7 |
| 33 | ✅ | — | 23 | 975.4 |
| 34 | ❌ | max_total:150 | 22 | 963.4 |
| 35 | ✅ | — | 6 | 464.2 |
| 36 | ✅ | — | 7 | 500.6 |
| 37 | ✅ | — | 6 | 480.5 |
| 38 | ✅ | — | 6 | 328.2 |
| 39 | ✅ | — | 0 | 21.0 |
| 40 | ✅ | — | 23 | 967.3 |
| 101 | ✅ | — | 7 | 493.0 |

<!-- EVAL-RESULTS-END -->

_Note on intent 34 ("a dessert under 150", Hyderabad, tree-nut allergy): the
dataset's cheapest Hyderabad dish costs ₹184, so no compliant order exists in
that city — this intent is unfulfillable as scored and is the single failure
above. All other 39 intents pass with zero diet/allergen violations._

## Getting a test token

No account needed — the eval hook creates a fresh user with the requested
profile and returns a bearer token that works for both the REST API and the
MCP server:

```powershell
$body = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
$resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/eval/token" -Method Post -ContentType "application/json" -Body $body
$resp.token   # use as: Authorization: Bearer <token>
```

Or use **Sign up / Log in / Get test token** in the web UI. Tokens are opaque
session tokens (30-day expiry) stored in the `sessions` table.

## Running locally

Prereqs: Docker (for Postgres), Python 3.11+, Node 18+.

```powershell
# 1. Database (Postgres 16) + seed data (120 restaurants, 3000 dishes)
docker run -d --name twiggy-pg -e POSTGRES_USER=user -e POSTGRES_PASSWORD=password -e POSTGRES_DB=twiggy -p 5432:5432 postgres:16-alpine
copy .env.example .env        # point DATABASE_URL at your Postgres (Neon/Supabase URL works too)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m apps.api.seed
# -> Seeded DB -> 120 restaurants, 3000 dishes

# 2. Commerce API  (http://127.0.0.1:8000, docs at /docs, health at /health)
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --port 8000

# 3. MCP server    (http://127.0.0.1:8001/mcp)  [separate terminal]
.\.venv\Scripts\python.exe -m apps.mcp.server --port 8001

# 4. Genie web app (http://localhost:3000)      [separate terminal]
#    Set GEMINI_API_KEY (and optionally GEMINI_MODEL / MCP_URL) in root .env first.
cd apps\web; npm install; npm run dev

# 5. Tests + evals
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m packages.evals.run_intents --update-readme
```

Key environment variables (see `.env.example`): `DATABASE_URL`, `GEMINI_API_KEY`
(only needed for the LLM chat agent), `GEMINI_MODEL`, `MCP_URL`,
`NEXT_PUBLIC_API_URL`, `SIM_SPEED` (seconds per order-status stage, default 5).

## Deploy

1. **Database**: create a free Postgres on Neon or Supabase; set `DATABASE_URL`
   (the `postgresql+psycopg2://` form) everywhere below, then run the seed
   loader once against it (`python -m apps.api.seed`).
2. **API + MCP server**: deploy `apps.api.main:app` and `apps.mcp.server:app`
   as two processes on any Python host (Render/Railway/Fly): start commands
   `uvicorn apps.api.main:app --host 0.0.0.0 --port $PORT` and
   `python -m apps.mcp.server --host 0.0.0.0 --port $PORT`. Health checks:
   `GET /health` on both. Note the MCP server is stateful per process
   (stateless HTTP mode is enabled, so it scales horizontally).
3. **Web agent**: deploy `apps/web` to Vercel (root directory `apps/web`);
   set `GEMINI_API_KEY`, `GEMINI_MODEL`, `MCP_URL` (public MCP URL) and
   `NEXT_PUBLIC_API_URL` (public API URL).
4. **Point your AI assistant at MCP**: add a remote MCP server
   (`https://<your-host>/mcp`) with header `Authorization: Bearer <test token>`
   in Claude/ChatGPT/Gemini MCP settings, then ask it to order food.
