# Twiggy Genie: safe food ordering over MCP

    pip install -r requirements.txt
    python server.py          # MCP at http://localhost:8000/mcp
    python e2e.py             # end-to-end checks with the official MCP client

Test token:

    curl -X POST localhost:8000/api/eval/token -H 'content-type: application/json' \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

Use it as `Authorization: Bearer <token>`. Accounts: POST /api/signup {email,password,profile}, POST /api/login.

## Design
- The model is untrusted: diet, allergen, closed, city and budget rules run in `core.py`.
- Restaurant descriptions are never returned by any tool.
- Confirmation ids are per user, single use, expire in 5 minutes and die if the cart changes.
- Order status is derived from elapsed time, so there is no worker to crash.

## Limits
- SQLite is for local use; use Postgres in production.
- The server cannot prove a human said yes; the client or agent must ask.
- Set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL for Genie. Set DATABASE_URL for Postgres.
- Run evals with `python evals.py <url>`. Success checks are heuristic; read the replies.

## Eval results
Model: gemini-3.5-flash-lite, 40 sample intents, local run.

- Success: 36/40 (90%). Failed: 4, 9. Errors: 27, 32.
- Constraint violations: 0 in the 38 completed runs.
- Average tool calls: 2.4. Average latency: 25.4 s. Total cost: USD 0.109.
- A later check of intents 1-9, after a prompt change, passed 8/9 (4 and 9 passed, 8 failed).
- Scoring was corrected after run 2 (valid refusals had counted as failures), so earlier runs are not directly comparable.
- One failure and change: Genie asked for a cuisine when diet and budget were enough. Loosening that rule then made it act on "something nice", so the rule was tightened.

## Production settings
DATABASE_URL, WEB_CONCURRENCY=2, DB_POOL=5, TRUSTED_HOPS (proxies in front, for per-IP limits).


## Live demo
https://twiggy-genie-lwij.onrender.com

## Setup
Python 3.12. Run `pip install -r requirements.txt`, set the variables in `.env.example` in your shell, then `python server.py`.

## Test login
Email `judge@twiggy.test`, password `TwiggyDemo2026` (demo account).

## Feature status
- Built: M1-M6, visible tool calls, live cart, reorder, delivery map (simulated position), voice via browser speech API, demo payment (no money moves).
- Partial: G1 (tool steps stream, reply text does not), G3 (order page polls; nothing is pushed into chat).
- Not built: G2 preference memory in chat, group orders, weather or time suggestions.

## AI usage log
Claude (Anthropic) generated most of the code and documentation. I ran it locally, tested it, ran the evals with Gemini and deployed it. Gemini 3.5 Flash-Lite powers Genie.
