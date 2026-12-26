"""Run from the backend folder:  python -m tests.test_rules   (no server or key needed)"""
import json, os, tempfile, pathlib
import httpx
from app import ai, main

def get(cid): return main.one_case(cid)
ai.CACHE = pathlib.Path(tempfile.mkdtemp()) / "cache.json"
main.reset_state()
acts = {c["id"]: get(c["id"])["decision"]["action"] for c in main.SEED["cases"]}
for c in main.SEED["cases"]:
    want, got = c["truth"]["action"], acts[c["id"]]
    assert got == want or (got, want) == ("vip_hold", "collect"), (c["id"], got, want)
assert "vip_hold" in acts.values()

# Dispute changes the buyer's other case and adds a next-bill note
a, b = [c["id"] for c in main.SEED["cases"] if c["buyer_id"] == "B04"]
main.act(a, main.Action(action="approve_send", message="hi"))
main.outcome(a, main.Outcome(outcome="buyer_disputed"))
assert get(b)["decision"]["action"] == "needs_check" and get(b)["next_bill_note"]

# Edited message with no key: safe fallback
main.reset_state(); os.environ.pop("GEMINI_API_KEY", None)
r = main.reread("C01", main.Reread(message="We cut money for poor service"))
assert not r["ok"] and r["case"]["decision"]["action"] == "needs_check"

# Gemini path, with a fake reply standing in for Google
class Fake:
    def raise_for_status(self): pass
    def json(self):
        out = {"reason": "penalty", "claimed_amount": None, "certificate_promised": False,
               "confidence": 0.9, "quote": "poor service", "invoice_numbers": []}
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}
httpx.post = lambda *a, **k: Fake()
os.environ["GEMINI_API_KEY"] = "fake"
r = main.reread("C01", main.Reread(message="We cut money for poor service"))
assert r["ok"] and r["case"]["reading"]["source"] == "gemini"
assert r["case"]["decision"]["headline"] == "Numbers and message disagree"

# Hold, then act later
main.reset_state()
main.act("C01", main.Action(action="hold"))
assert get("C01")["tab"] == "vip_hold"
main.act("C01", main.Action(action="write_off"))
assert get("C01")["tab"] == "resolved"
print("All rule tests passed.")
