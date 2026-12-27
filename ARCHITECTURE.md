# Architecture
Browser -> web.py (REST, Genie agent) -> server.py (MCP over HTTP) -> core.py (rules) -> Postgres or SQLite

- Genie reaches food data through the same MCP tools as outside clients.
- core.py enforces diet, allergen, city, closed and confirmation rules.
- Genie can place only a preview that existed before the user's "yes".
- SQLite (local only) has one global write lock.
- Rate limits live in the database, so all instances share them.
- Postgres uses a connection pool and per-user locks.
- Strict CSP and security headers, 32 KB body limit, logout revokes the token.

## Diagram
```mermaid
flowchart LR
  B[Browser] --> W[REST and Genie agent]
  C[MCP clients] --> M[MCP server /mcp]
  W --> M
  W --> L[Gemini]
  M --> K[core.py rules]
  W --> K
  K --> D[(Postgres)]
```

## Data model
- users: id, email, password hash, profile, cart
- tokens: token hash, user, expiry
- confirms: id, user, cart, total, warning flag, expiry
- orders: id, user, details, created, cancelled
- chats: user, history
- rate: key, time window, count

## Trade-offs
- Order status is computed from time: simple, but not a real kitchen feed.
- Diet and profile allergens are enforced in code. An allergy mentioned only in chat relies on the model.
- Asking versus acting is a prompt rule, so it can vary between runs.
- Not load-tested.
