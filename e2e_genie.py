import httpx, sys
URL = "http://localhost:8000"
t = httpx.post(URL + "/api/eval/token", json={"diet": "veg", "city": "Pune", "budget": 500}).json()["token"]
say = lambda x: httpx.post(URL + "/api/chat", headers={"Authorization": "Bearer " + t}, json={"text": x}, timeout=60).text
first = say("food under 300"); second = say("yes")
assert "preview_order" in first and "place_order" not in first, first
assert "PLACED" in second, second
print("GENIE CHECKS PASSED")
