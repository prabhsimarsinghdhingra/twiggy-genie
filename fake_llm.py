"""Scripted stand-in model so the agent loop can be tested without an API key."""
import json, re, uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

async def chat(req):
    m = (await req.json())["messages"]
    last = max(i for i, x in enumerate(m) if x["role"] == "user")
    done = [x["content"] for x in m[last:] if x["role"] == "tool"]
    cid = re.search(r"confirmation_id (\S+?)(\.| and)", m[0]["content"])
    call = None
    if m[last]["content"] == "yes":
        if cid and not done: call = ("place_order", {"confirmation_id": cid[1]})
    elif not done: call = ("search_restaurants", {"max_price": 300})
    elif len(done) == 1: call = ("add_to_cart", {"dish_id": re.search(r"D\d{4}", done[0])[0]})
    elif len(done) == 2: call = ("preview_order", {})
    msg = {"role": "assistant", "content": "" if call else "ok?"}
    if call: msg["tool_calls"] = [{"id": f"c{len(m)}", "type": "function", "function": {"name": call[0], "arguments": json.dumps(call[1])}}]
    return JSONResponse({"choices": [{"message": msg}]})

uvicorn.run(Starlette(routes=[Route("/chat/completions", chat, methods=["POST"])]), port=9999, log_level="error", workers=1)
