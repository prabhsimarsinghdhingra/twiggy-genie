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
Not run with a real model yet.

## Production settings
DATABASE_URL, WEB_CONCURRENCY=2, DB_POOL=5, TRUSTED_HOPS (proxies in front, for per-IP limits).
