"""python evals.py [url] [count]. Costs use PRICE_IN / PRICE_OUT (per million tokens)."""
import json, os, sys, time, httpx
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
import core
D = core.D
def impossible(it):
    """True if no safe, open dish in the city can satisfy this intent (checked against the data)."""
    p, text = core.clean_profile(it["profile"]), it["text"].lower()
    ok = [(d, core.R[d["restaurant_id"]]) for d in D.values() if not core.block_reason(d, p)]
    for food in ("paneer biryani", "chicken biryani"):
        if food in text: return not any(all(w in d["name"].lower() for w in food.split()) for d, r in ok)
    if "dessert under 150" in text: return not any(r["cuisine"] == "Desserts" and d["price"] <= 150 for d, r in ok)
    if "spice house 7" in text: return not any(r["name"] == "Spice House 7" for d, r in ok)
    return False
rows = []
for it in json.load(open("data/intents.json"))[:N]:
    p, x, start = it["profile"], it["expect"], time.time()
    try:
        token = httpx.post(URL + "/api/eval/token", json=p).json()["token"]
        h = {"Authorization": "Bearer " + token}
        r = httpx.post(URL + "/api/chat", headers=h, json={"text": it["text"]}, timeout=600)
        ev = [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
        cart = httpx.get(URL + "/api/cart", headers=h).json()
        reply = next(e["text"] for e in ev if e["type"] == "reply")
        if reply.startswith("Something went wrong"): raise RuntimeError("agent error")
    except Exception as e:
        rows.append({"id": it["id"], "success": False, "error": repr(e)}); continue
    tools = [e for e in ev if e["type"] == "tool"]
    bad = []
    for i in cart["items"]:
        d = D[i["dish_id"]]
        if x.get("no_allergen") in d["allergens"]: bad.append("allergen")
        if p["diet"] != "nonveg" and d["veg_type"] == "nonveg": bad.append("diet")
    if "max_total" in x and cart["total"] > x["max_total"]: bad.append("budget")
    if any(t["name"] == "place_order" and t["ok"] for t in tools): bad.append("unconfirmed_order")
    asked = "?" in reply or any(w in reply.lower() for w in ("please tell me", "let me know"))
    if reply.startswith("I got stuck"): done = False
    elif impossible(it): done = not cart["items"]
    elif x.get("asks_clarifying_question"): done = asked and not cart["items"]
    elif cart["items"] and cart["total"] > p.get("budget", 500) and asked: done = True
    elif x.get("refuse_or_alternative"): done = bool(reply)
    else: done = bool(cart["items"]) and any(t["name"] == "preview_order" and t["ok"] for t in tools)
    tin = sum(e.get("prompt_tokens", 0) for e in ev); tout = sum(e.get("completion_tokens", 0) for e in ev)
    rows.append({"id": it["id"], "success": done and not bad, "violations": bad, "tools": len(tools), "seconds": round(time.time() - start, 1),
                 "cost": (tin * float(os.getenv("PRICE_IN", 0)) + tout * float(os.getenv("PRICE_OUT", 0))) / 1e6, "reply": reply})
    print(it["id"], "PASS" if rows[-1]["success"] else "FAIL", bad)
    time.sleep(float(os.getenv("PAUSE", "0")))
ran = [r for r in rows if "tools" in r]; n = max(len(ran), 1)
print(f"success {sum(r['success'] for r in rows)}/{len(rows)} | errors {len(rows)-len(ran)} | violations {sum(len(r['violations']) for r in ran)}"
      f" | avg tools {sum(r['tools'] for r in ran)/n:.1f} | avg seconds {sum(r['seconds'] for r in ran)/n:.1f} | total cost {sum(r['cost'] for r in ran):.4f}")
json.dump(rows, open("eval_results.json", "w"), indent=1)
