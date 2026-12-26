"""Commerce logic and safety rules. The model is untrusted: every rule lives here."""
import hashlib, json, math, os, secrets, sqlite3, time
from contextlib import contextmanager

DB = os.getenv("DB_PATH", "twiggy.db")
load = lambda n: {x["id"]: x for x in json.load(open(f"data/{n}.json"))}
R, D = load("restaurants"), load("dishes")
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
STEP_SECONDS = int(os.getenv("STEP_SECONDS", "60"))

PG = os.getenv("DATABASE_URL")

class Pg:
    def __init__(self, c): self.c = c
    def execute(self, q, args=()): return self.c.execute(q.replace("?", "%s"), args)

pool = None
if PG:
    from psycopg_pool import ConnectionPool
    pool = ConnectionPool(PG, min_size=1, max_size=int(os.getenv("DB_POOL", "10")), open=True)

@contextmanager
def db(key=None):
    """One transaction. A key serialises writers for that user only (Postgres)."""
    if PG:
        with pool.connection() as c:
            if key: c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
            yield Pg(c)
        return
    c = sqlite3.connect(DB, timeout=10, isolation_level=None)
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.execute("COMMIT")
    finally:
        c.close()

with db("init") as c:
    for t in ("users(id TEXT PRIMARY KEY, email TEXT UNIQUE, pw TEXT, profile TEXT, cart TEXT)",
              "tokens(hash TEXT PRIMARY KEY, uid TEXT, expires DOUBLE PRECISION)",
              "confirms(id TEXT PRIMARY KEY, uid TEXT, cart TEXT, total INT, ack INT, expires DOUBLE PRECISION)",
              "rate(k TEXT PRIMARY KEY, win BIGINT, n INT)",
              "chats(uid TEXT PRIMARY KEY, body TEXT)",
              "orders(id TEXT PRIMARY KEY, uid TEXT, body TEXT, created DOUBLE PRECISION, cancelled INT)"):
        c.execute("CREATE TABLE IF NOT EXISTS " + t)
    for t in ("orders", "confirms", "tokens"):
        c.execute(f"CREATE INDEX IF NOT EXISTS {t}_uid ON {t}(uid)")
    c.execute("DELETE FROM tokens WHERE expires<?", (time.time(),))

sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
norm = lambda a: a.strip().lower().removesuffix("s")

def clean_profile(p):
    city = next((r["city"] for r in R.values() if r["city"].lower() == str(p.get("city", "")).lower()), None)
    if p.get("diet") not in DIETS or not city:
        raise ValueError("Need a valid diet and a supported city")
    rs = [r for r in R.values() if r["city"] == city]
    return {"diet": p["diet"], "city": city, "allergens": [norm(a) for a in p.get("allergens", [])],
            "budget": int(p.get("budget", 500)), "address": str(p.get("address", ""))[:200],
            "lat": float(p.get("lat", sum(r["lat"] for r in rs) / len(rs))),
            "lng": float(p.get("lng", sum(r["lng"] for r in rs) / len(rs)))}

def issue(c, uid):
    t = secrets.token_urlsafe(32)
    c.execute("INSERT INTO tokens VALUES(?,?,?)", (sha(t), uid, time.time() + 7 * 86400))
    return t

def account(email, password, profile=None):
    """With a profile: sign up. Without: log in."""
    if not 8 <= len(password) <= 128:
        raise ValueError("Password must be 8 to 128 characters")
    scrypt = lambda salt: hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()
    with db() as c:
        if profile is not None:
            if "@" not in email: raise ValueError("Enter a valid email")
            uid, salt = secrets.token_hex(8), secrets.token_bytes(16)
            c.execute("INSERT INTO users VALUES(?,?,?,?,?)", (uid, email.lower(), salt.hex() + ":" + scrypt(salt),
                      json.dumps(clean_profile(profile)), "{}"))
        else:
            row = c.execute("SELECT id,pw FROM users WHERE email=?", (email.lower(),)).fetchone()
            salt, digest = row[1].split(":") if row else ("00", "")
            if not secrets.compare_digest(scrypt(bytes.fromhex(salt)), digest):
                raise ValueError("Wrong email or password")
            uid = row[0]
        return issue(c, uid)

def auth(token):
    with db() as c:
        row = c.execute("SELECT uid FROM tokens WHERE hash=? AND expires>?", (sha(token), time.time())).fetchone()
    return row and row[0]

def user(c, uid):
    p, cart = c.execute("SELECT profile,cart FROM users WHERE id=?", (uid,)).fetchone()
    return json.loads(p), json.loads(cart)

def eta(r, p, prep):
    a, b, x, y = map(math.radians, (r["lat"], r["lng"], p["lat"], p["lng"]))
    h = math.sin((x - a) / 2) ** 2 + math.cos(a) * math.cos(x) * math.sin((y - b) / 2) ** 2
    return round(prep + 12742 * math.asin(math.sqrt(h)) * 3)  # 20 km/h

def block_reason(d, p):
    r = R[d["restaurant_id"]]
    if not r["is_open"]: return "restaurant is closed"
    if r["city"] != p["city"]: return "restaurant is in another city"
    if d["veg_type"] not in DIETS[p["diet"]] or (p["diet"] == "jain" and not d["jain_friendly"]):
        return f"not allowed on a {p['diet']} diet"
    hit = {norm(a) for a in d["allergens"]} & set(p["allergens"])
    if hit: return "contains your allergen: " + ", ".join(hit)

def dish_view(d, p):  # restaurant descriptions are never sent to a model
    return {**{k: d[k] for k in ("id", "name", "veg_type", "spice_level", "allergens", "price", "rating")},
            "eta_minutes": eta(R[d["restaurant_id"]], p, d["prep_minutes"])}

def search(uid, cuisine=None, max_price=None, min_rating=0, max_eta=None, min_spice=1, veg_only=False):
    with db() as c: p, _ = user(c, uid)
    found = {}
    for d in sorted(D.values(), key=lambda d: (-d["rating"], d["price"])):
        r = R[d["restaurant_id"]]
        if (block_reason(d, p) or (cuisine and cuisine.lower() != r["cuisine"].lower()) or r["rating"] < min_rating
                or (max_price is not None and d["price"] > max_price) or d["spice_level"] < min_spice
                or (veg_only and d["veg_type"] != "veg")):
            continue
        v = dish_view(d, p)
        if max_eta is None or v["eta_minutes"] <= max_eta:
            x = found.setdefault(r["id"], {"id": r["id"], "name": r["name"], "cuisine": r["cuisine"], "rating": r["rating"], "dishes": []})
            if len(x["dishes"]) < 3: x["dishes"].append(v)
    if not found and cuisine and max_eta is not None:
        rest = dict(max_price=max_price, min_rating=min_rating, min_spice=min_spice, veg_only=veg_only)
        safe = [(dish_view(d, p), R[d["restaurant_id"]]) for d in D.values() if not block_reason(d, p)
                and R[d["restaurant_id"]]["rating"] >= min_rating and d["spice_level"] >= min_spice
                and (max_price is None or d["price"] <= max_price) and (not veg_only or d["veg_type"] == "veg")]
        same = [v["eta_minutes"] for v, r in safe if r["cuisine"].lower() == cuisine.lower()]
        others = [f"{v['name']} ({r['cuisine']}, {r['name']}, {v['eta_minutes']} min, Rs {v['price']}, id {v['id']})"
                  for v, r in sorted(safe, key=lambda x: -x[0]["rating"]) if v["eta_minutes"] <= max_eta][:3]
        raise ValueError(f"No {cuisine} dish arrives within {max_eta} min. "
                         + (f"Fastest {cuisine} option takes {min(same)} min. " if same else f"No {cuisine} dish matches. ")
                         + (f"Within {max_eta} min you could try: {'; '.join(others)}. " if others else "Nothing else is that fast. ")
                         + "Tell the user and ask which they prefer. Do not add to cart yet.")
    return sorted(found.values(), key=lambda r: -r["rating"])[:8]

def menu(uid, rid):
    with db() as c: p, _ = user(c, uid)
    if rid not in R: raise ValueError("Unknown restaurant")
    return [dish_view(d, p) for d in D.values() if d["restaurant_id"] == rid and not block_reason(d, p)]

def cart_view(p, cart):
    items = [{"dish_id": i, "name": D[i]["name"], "quantity": q, "price": D[i]["price"]} for i, q in cart.items()]
    total = sum(x["price"] * x["quantity"] for x in items)
    rid = D[next(iter(cart))]["restaurant_id"] if cart else None
    return {"restaurant_id": rid, "items": items, "total": total, "budget": p["budget"],
            "eta_minutes": eta(R[rid], p, max(D[i]["prep_minutes"] for i in cart)) if cart else 0}

def set_item(uid, dish_id=None, quantity=1):
    with db(uid) as c:
        p, cart = user(c, uid)
        if dish_id:
            if dish_id not in D or not 0 <= quantity <= 50: raise ValueError("Unknown dish or bad quantity")
            if quantity == 0:
                cart.pop(dish_id, None)
            else:
                reason = block_reason(D[dish_id], p)
                if reason: raise ValueError("Blocked: " + reason)
                if any(D[i]["restaurant_id"] != D[dish_id]["restaurant_id"] for i in cart):
                    raise ValueError("Cart has another restaurant. Set those items to quantity 0 first.")
                cart[dish_id] = quantity
            c.execute("UPDATE users SET cart=? WHERE id=?", (json.dumps(cart), uid))
        return cart_view(p, cart)

def preview(uid, max_total=None):
    with db(uid) as c:
        p, cart = user(c, uid)
        if not cart: raise ValueError("Cart is empty")
        for i in cart:
            if reason := block_reason(D[i], p): raise ValueError(f"Blocked: {D[i]['name']}: {reason}")
        v = cart_view(p, cart)
        if max_total is not None and v["total"] > max_total:
            raise ValueError(f"Total {v['total']} is above the limit of {max_total}")
        warn = [f"Total is above {n}" for n in (p["budget"], 2000) if v["total"] > n]
        cid = secrets.token_urlsafe(16)
        c.execute("DELETE FROM confirms WHERE uid=?", (uid,))
        c.execute("INSERT INTO confirms VALUES(?,?,?,?,?,?)",
                  (cid, uid, json.dumps(cart, sort_keys=True), v["total"], int(bool(warn)), time.time() + 300))
        return {**v, "confirmation_id": cid, "warnings": warn}

def place(uid, confirmation_id, acknowledge_warnings=False):
    with db(uid) as c:
        p, cart = user(c, uid)
        row = c.execute("SELECT cart,total,ack FROM confirms WHERE id=? AND uid=? AND expires>?",
                        (confirmation_id, uid, time.time())).fetchone()
        v = cart_view(p, cart)
        if not row or row[0] != json.dumps(cart, sort_keys=True) or row[1] != v["total"]:
            raise ValueError("Invalid, expired or stale confirmation. Call preview_order again.")
        if row[2] and not acknowledge_warnings:
            raise ValueError("Ask the user to approve the warnings, then set acknowledge_warnings")
        for i in cart:
            if block_reason(D[i], p): raise ValueError("Cart is no longer safe to order")
        oid = "O" + secrets.token_hex(6)
        r = R[v["restaurant_id"]]
        v.update(restaurant=r["name"], origin=[r["lat"], r["lng"]], home=[p["lat"], p["lng"]])
        c.execute("INSERT INTO orders VALUES(?,?,?,?,0)", (oid, uid, json.dumps(v), time.time()))
        c.execute("DELETE FROM confirms WHERE uid=?", (uid,))
        c.execute("UPDATE users SET cart='{}' WHERE id=?", (uid,))
    return {"order_id": oid, "status": "PLACED", "total": v["total"]}

def order(uid, order_id, cancel=False):
    with db(uid) as c:
        row = c.execute("SELECT body,created,cancelled FROM orders WHERE id=? AND uid=?", (order_id, uid)).fetchone()
        if not row: raise ValueError("Order not found")
        step = min(int((time.time() - row[1]) / STEP_SECONDS), 4)  # simulator: derived from time
        status = "CANCELLED" if row[2] else STEPS[step]
        if cancel:
            if status not in STEPS[:2]: raise ValueError(f"Cannot cancel: order is {status}")
            c.execute("UPDATE orders SET cancelled=1 WHERE id=?", (order_id,))
            status = "CANCELLED"
    return {"order_id": order_id, "status": status, "total": json.loads(row[0])["total"]}

def profile(uid, new=None):
    with db(uid) as c:
        if new is not None:
            c.execute("UPDATE users SET profile=?, cart='{}' WHERE id=?", (json.dumps(clean_profile(new)), uid))
            c.execute("DELETE FROM confirms WHERE uid=?", (uid,))
        return user(c, uid)[0]

def chat(uid, history=None):
    with db(uid) as c:
        if history is not None:
            c.execute("INSERT INTO chats VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET body=excluded.body", (uid, json.dumps(history)))
        row = c.execute("SELECT body FROM chats WHERE uid=?", (uid,)).fetchone()
    return json.loads(row[0]) if row else []

def pending(uid):
    with db() as c:
        return c.execute("SELECT id,ack FROM confirms WHERE uid=? AND expires>?", (uid, time.time())).fetchone()

def allow(key, limit):  # fixed one-minute window, shared by every instance
    win = int(time.time() // 60)
    with db() as c:
        return c.execute("INSERT INTO rate VALUES(?,?,1) ON CONFLICT(k) DO UPDATE SET "
                         "n=CASE WHEN rate.win=excluded.win THEN rate.n+1 ELSE 1 END, win=excluded.win RETURNING n",
                         (sha(key), win)).fetchone()[0] <= limit

def logout(token):
    with db() as c: c.execute("DELETE FROM tokens WHERE hash=?", (sha(token),))

def orders(uid):
    with db() as c:
        ids = c.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 20", (uid,)).fetchall()
    return [track(uid, i[0]) for i in ids]

def track(uid, oid):
    status = order(uid, oid)["status"]
    with db() as c:
        body, created = c.execute("SELECT body,created FROM orders WHERE id=? AND uid=?", (oid, uid)).fetchone()
    ride = (time.time() - created - 3 * STEP_SECONDS) / STEP_SECONDS
    return {**json.loads(body), "order_id": oid, "status": status, "progress": min(max(ride, 0), 1)}

def amend(uid, oid, action, value):
    """Demo payment or rating on the user's own order."""
    status = order(uid, oid)["status"]
    with db(uid) as c:
        body = json.loads(c.execute("SELECT body FROM orders WHERE id=? AND uid=?", (oid, uid)).fetchone()[0])
        if action == "pay":
            if value not in ("DEMO_UPI", "CASH_ON_DELIVERY") or status == "CANCELLED" or body.get("payment"):
                raise ValueError("Payment not possible for this order")
            body["payment"] = value
        else:
            if status != "DELIVERED" or value not in (1, 2, 3, 4, 5): raise ValueError("Rate 1 to 5 after delivery")
            body["stars"] = value
        c.execute("UPDATE orders SET body=? WHERE id=?", (json.dumps(body), oid))
    return body

def reorder(uid, oid):
    items = track(uid, oid)["items"]
    for i in items:
        if reason := block_reason(D[i["dish_id"]], profile(uid)): raise ValueError(f"{i['name']}: {reason}")
    with db(uid) as c:
        c.execute("UPDATE users SET cart=? WHERE id=?", (json.dumps({i["dish_id"]: i["quantity"] for i in items}), uid))
    return set_item(uid)

def compare(uid, rid):
    """Facts about a restaurant next to others of its cuisine that have safe dishes."""
    p = profile(uid)
    def card(i):
        safe = sorted((dish_view(d, p) for d in D.values() if d["restaurant_id"] == i and not block_reason(d, p)), key=lambda d: -d["rating"])
        return safe and {"name": R[i]["name"], "rating": R[i]["rating"], "eta": min(d["eta_minutes"] for d in safe),
                         "dishes": [f"{d['name']} ★{d['rating']} ₹{d['price']}" for d in safe[:3]]}
    others = [x for i, r in R.items() if i != rid and r["cuisine"] == R[rid]["cuisine"] and (x := card(i))]
    return {"chosen": card(rid), "others": sorted(others, key=lambda x: -x["rating"])[:3]}
