# Architecture
Browser -> web.py (REST, Genie agent) -> server.py (MCP over HTTP) -> core.py (rules) -> Postgres or SQLite

- Genie reaches food data through the same MCP tools as outside clients.
- core.py enforces diet, allergen, city, closed and confirmation rules.
- Genie can place only a preview that existed before the user's "yes".
- SQLite (local only) has one global write lock.
- Rate limits live in the database, so all instances share them.
- Postgres uses a connection pool and per-user locks.
- Strict CSP and security headers, 32 KB body limit, logout revokes the token.
