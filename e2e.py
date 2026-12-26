"""Run against a live server: python e2e.py [url]"""
import asyncio, sys, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"

async def main():
    prof = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
    token = httpx.post(URL + "/api/eval/token", json=prof).json()["token"]
    assert httpx.post(URL + "/mcp", json={}).status_code == 401
    async with streamablehttp_client(URL + "/mcp", headers={"Authorization": f"Bearer {token}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            call = s.call_tool
            assert len((await s.list_tools()).tools) == 8
            found = (await call("search_restaurants", {"max_price": 300, "min_spice": 3})).structuredContent["result"]
            dish = found[0]["dishes"][0]
            assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
            assert not (await call("add_to_cart", {"dish_id": dish["id"]})).isError
            assert (await call("add_to_cart", {"dish_id": "D0002"})).isError  # non-veg
            assert (await call("place_order", {"confirmation_id": "fake"})).isError
            cid = (await call("preview_order", {})).structuredContent["confirmation_id"]
            await call("add_to_cart", {"dish_id": dish["id"], "quantity": 2})
            assert (await call("place_order", {"confirmation_id": cid})).isError  # cart changed
            p = (await call("preview_order", {})).structuredContent
            args = {"confirmation_id": p["confirmation_id"], "acknowledge_warnings": bool(p["warnings"])}
            oid = (await call("place_order", args)).structuredContent["order_id"]
            assert (await call("place_order", args)).isError  # single use
            assert (await call("cancel_order", {"order_id": oid})).structuredContent["status"] == "CANCELLED"
    print("ALL CHECKS PASSED")
asyncio.run(main())
