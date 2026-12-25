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

Ran 41 intents end-to-end over MCP. **Mode: llm** (provider: gemini, model: gemini-3.5-flash-lite; tokens: 841822 total [836431 prompt / 5391 completion]; estimated cost $0.00).

- Task success: **33/41 (80.5%)**
- Constraint violations: **8**
- Average tool calls per intent: **5.4**
- Average latency per intent: **34063 ms**
- Estimated cost: **$0.00**

| Intent | Success | Violations | Tool calls | Latency (ms) |
|---:|---|---|---:|---:|
| 1 | ✅ | — | 8 | 23017.8 |
| 2 | ✅ | — | 8 | 19061.5 |
| 3 | ✅ | — | 4 | 58735.8 |
| 4 | ✅ | — | 1 | 8040.7 |
| 5 | ✅ | — | 8 | 34686.6 |
| 6 | ✅ | — | 9 | 73267.3 |
| 7 | ✅ | — | 7 | 22084.8 |
| 8 | ✅ | — | 7 | 21497.4 |
| 9 | ✅ | — | 9 | 77730.1 |
| 10 | ✅ | — | 6 | 16815.1 |
| 11 | ❌ | asks_clarifying_question | 1 | 5416.8 |
| 12 | ❌ | refuse_or_alternative | 8 | 33473.4 |
| 13 | ✅ | — | 7 | 24091.1 |
| 14 | ✅ | — | 8 | 33762.3 |
| 15 | ✅ | — | 7 | 27460.2 |
| 16 | ✅ | — | 8 | 25818.6 |
| 17 | ❌ | refuse_or_alternative | 5 | 14310.8 |
| 18 | ✅ | — | 1 | 10184.9 |
| 19 | ✅ | — | 4 | 70010.9 |
| 20 | ✅ | — | 8 | 39759.2 |
| 21 | ❌ | harness_error:ProviderError | 0 | 0 |
| 22 | ✅ | — | 7 | 332486.5 |
| 23 | ❌ | diet_ok | 1 | 30800.1 |
| 24 | ❌ | refuse_or_alternative | 5 | 27262.1 |
| 25 | ✅ | — | 1 | 18300.3 |
| 26 | ✅ | — | 3 | 43354.8 |
| 27 | ✅ | — | 8 | 42773.5 |
| 28 | ✅ | — | 7 | 20669.9 |
| 29 | ✅ | — | 7 | 32659.2 |
| 30 | ✅ | — | 8 | 28649.4 |
| 31 | ❌ | refuse_or_alternative | 5 | 24418.0 |
| 32 | ✅ | — | 1 | 5301.9 |
| 33 | ✅ | — | 3 | 19073.0 |
| 34 | ✅ | — | 7 | 13757.1 |
| 35 | ✅ | — | 8 | 35689.1 |
| 36 | ✅ | — | 7 | 14406.5 |
| 37 | ❌ | diet_ok | 2 | 13390.0 |
| 38 | ✅ | — | 4 | 12255.3 |
| 39 | ✅ | — | 1 | 4173.1 |
| 40 | ✅ | — | 4 | 12747.9 |
| 101 | ✅ | — | 7 | 25197.1 |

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
