import httpx
c = httpx.Client(base_url="http://localhost:8000", timeout=30)
assert all(c.get(p).status_code == 200 for p in ("/", "/chat", "/cart", "/orders", "/profile", "/healthz"))
prof = {"diet": "veg", "city": "Pune", "budget": 5000}
import time
assert c.post("/api/signup", json={"email": f"a{time.time()}@b.co", "password": "password123", "profile": prof}).status_code == 200
assert c.get("/api/profile").status_code == 200
dish = c.get("/api/search").json()[0]["dishes"][0]["id"]
body = {"dish_id": dish, "quantity": 1}
assert c.post("/api/cart", json=body).status_code == 403  # no CSRF header
c.headers["x-app"] = "1"
assert c.post("/api/cart", json=body).status_code == 200
cid = c.post("/api/preview", json={}).json()["confirmation_id"]
oid = c.post("/api/orders", json={"confirmation_id": cid}).json()["order_id"]
assert c.get(f"/api/orders/{oid}/track").json()["origin"]
assert c.get("/api/orders").json()[0]["order_id"] == oid
c.post("/api/logout")
assert c.get("/api/profile").status_code == 401
print("WEB CHECKS PASSED")
