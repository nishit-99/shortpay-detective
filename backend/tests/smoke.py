"""Run with the server up:  python tests/smoke.py"""
import httpx
c = httpx.Client(base_url="http://127.0.0.1:8000/api")
c.post("/reset")
s = c.get("/summary").json()
print("Fixed rule alerts:", s["fixed_rule"]["alerts"], "| Ours to collect:", s["ours"]["to_collect_cases"],
      "cases, Rs", s["ours"]["amount_collectable"])
print("Tabs:", s["tabs"])
print("Answer key:", s["answer_key"])
row = next(r for r in c.get("/cases").json() if r["decision"]["action"] == "collect")
cid = row["id"]
r = c.post(f"/cases/{cid}/action", json={"action": "approve_send", "message": row["draft_message"],
           "amount": row["decision"]["excess"], "payment_link": True})
print("Send:", r.status_code, "| Send twice:",
      c.post(f"/cases/{cid}/action", json={"action": "hold"}).status_code, "(409 is correct)")
print("Outcome:", c.post(f"/cases/{cid}/outcome", json={"outcome": "paid_via_link"}).status_code,
      "| Recovered: Rs", c.get("/summary").json()["recovered"])
c.post("/reset")
print("Reset done. All good." )
