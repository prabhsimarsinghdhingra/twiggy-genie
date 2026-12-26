import os, uuid
from typing import TypedDict
import uvicorn
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse
import core, web

mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

class Dish(TypedDict):
    id: str; name: str; veg_type: str; spice_level: int; allergens: list[str]; price: int; rating: float; eta_minutes: int
class Restaurant(TypedDict):
    id: str; name: str; cuisine: str; rating: float; dishes: list[Dish]
class Item(TypedDict):
    dish_id: str; name: str; quantity: int; price: int
class Cart(TypedDict):
    restaurant_id: str | None; items: list[Item]; total: int; budget: int; eta_minutes: int
class Preview(Cart):
    confirmation_id: str; warnings: list[str]
class Order(TypedDict):
    order_id: str; status: str; total: int

def me(ctx: Context) -> str:
    return ctx.request_context.request.scope["uid"]

@mcp.tool()
def search_restaurants(ctx: Context, cuisine: str | None = None, max_price: int | None = None, min_rating: float = 0,
                       max_eta: int | None = None, min_spice: int = 1, veg_only: bool = False) -> list[Restaurant]:
    """Search open restaurants. Results already respect the user's diet and allergens. max_price is per dish."""
    return core.search(me(ctx), cuisine, max_price, min_rating, max_eta, min_spice, veg_only)
@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> list[Dish]:
    """Dishes this user can safely order from one restaurant."""
    return core.menu(me(ctx), restaurant_id)
@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> Cart:
    """Set a dish's quantity in the cart (0 removes it)."""
    return core.set_item(me(ctx), dish_id, quantity)
@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return core.set_item(me(ctx))
@mcp.tool()
def preview_order(ctx: Context, max_total: int | None = None) -> Preview:
    """Price the cart and get a confirmation id. Pass max_total if the user named a limit. Show this to the user."""
    return core.preview(me(ctx), max_total)
@mcp.tool()
def place_order(ctx: Context, confirmation_id: str, acknowledge_warnings: bool = False) -> Order:
    """Only call after the user says yes to the preview."""
    return core.place(me(ctx), confirmation_id, acknowledge_warnings)
@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Current order status."""
    return core.order(me(ctx), order_id)
@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel before preparation starts."""
    return core.order(me(ctx), order_id, cancel=True)

def route(path):
    def wrap(fn):
        @mcp.custom_route(path, methods=["POST"])
        async def handler(req):
            try:
                body = await req.json()
                if path == "/api/login" and not core.allow("login:" + str(body.get("email", "")).lower(), 8):
                    return JSONResponse({"error": "too many attempts, wait a minute"}, 429)
                token = await run_in_threadpool(fn, body)
                res = JSONResponse({"token": token})
                if path != "/api/eval/token":
                    secure = req.headers.get("x-forwarded-proto", req.url.scheme) == "https"
                    res.set_cookie("session", token, max_age=7 * 86400, httponly=True, samesite="strict", secure=secure)
                return res
            except Exception:
                return JSONResponse({"error": "invalid request or credentials"}, 400)
        return fn
    return wrap

route("/api/eval/token")(lambda b: core.account(f"{uuid.uuid4()}@eval.test", uuid.uuid4().hex, b))
route("/api/signup")(lambda b: core.account(b["email"], b["password"], b["profile"]))
route("/api/login")(lambda b: core.account(b["email"], b["password"]))

web.register(mcp)
inner = mcp.streamable_http_app()

SECURE = [(b"content-security-policy", b"default-src 'self'; script-src 'self' https://cdnjs.cloudflare.com; style-src 'self' https://cdnjs.cloudflare.com; img-src 'self' data: https://tile.openstreetmap.org; frame-ancestors 'none'; base-uri 'none'"),
          (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"strict-origin-when-cross-origin"),
          (b"strict-transport-security", b"max-age=31536000")]

async def app(scope, receive, send):
    if scope["type"] == "http":
        head, raw = dict(scope["headers"]), send
        size = head.get(b"content-length", b"0")
        if (scope["method"] in ("POST", "PUT") and b"chunked" in head.get(b"transfer-encoding", b"")) or int(size) > 32_000:
            return await JSONResponse({"error": "body too large"}, 413)(scope, receive, raw)
        async def send(m):
            if m["type"] == "http.response.start": m["headers"] = list(m["headers"]) + SECURE
            await raw(m)
    if scope["type"] == "http" and scope["path"].startswith("/api/"):
        head = dict(scope["headers"])
        session = cookie_parser(head.get(b"cookie", b"").decode("latin1")).get("session")
        if session and b"authorization" not in head:
            if scope["method"] != "GET" and head.get(b"x-app") != b"1":  # CSRF guard
                return await JSONResponse({"error": "forbidden"}, 403)(scope, receive, send)
            scope["headers"] = [*scope["headers"], (b"authorization", ("Bearer " + session).encode("latin1"))]
    if scope["type"] == "http" and web.limited(scope):
        return await JSONResponse({"error": "slow down"}, 429)(scope, receive, send)
    if scope["type"] == "http" and scope["path"].startswith("/mcp"):
        token = dict(scope["headers"]).get(b"authorization", b"").decode().removeprefix("Bearer ")
        if not (uid := core.auth(token)):
            return await JSONResponse({"error": "unauthorized"}, 401)(scope, receive, send)
        scope["uid"] = uid
    await inner(scope, receive, send)

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")),
                workers=int(os.getenv("WEB_CONCURRENCY", "1")))
