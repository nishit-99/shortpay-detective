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

# A stated tax rate that does not explain the money goes to a person
from app import engine
def check(cid, rate=None, reason="tds", claim=None, bills=(), says=None):
    c = next(c for c in main.SEED["cases"] if c["id"] == cid)
    r = {"reason": reason, "claimed_amount": claim, "stated_tax_rate": rate, "confidence": 0.9,
         "quote": "", "certificate_promised": False, "source": "gemini",
         "invoice_numbers": list(bills), "stated_deposit": says}
    b = next(b for b in main.SEED["buyers"] if b["id"] == c["buyer_id"])
    d = engine.decide(c, b, r, main.DEFAULTS, {})
    return d, engine.draft(c, b, d)
for rate in (15, 11, 2):
    d, mail = check("C09", rate)
    assert d["conflicts"] and d["action"] == "needs_check" and f"tax at {rate}%" in mail, (rate, d)
assert not check("C09", 10)[0]["conflicts"]
assert check("C01", 10)[0]["conflicts"]          # note says 10%, only 2% held
assert not check("C01", 2)[0]["conflicts"]
assert not check("C15", 2, "penalty", 12000)[0]["conflicts"]  # 2% tax plus a penalty
assert not check("C15", 2, "penalty")[0]["conflicts"]

# Other contradictions between the note and the records
for k, word in (({"says": "yes"}, "challan"), ({"claim": 5000}, "break-up"), ({"bills": ["KST-9999"]}, "KST-9999")):
    d, mail = check("C09", **k)
    assert d["conflicts"] and d["action"] == "needs_check" and word in mail, (k, d)
assert check("C10", says="no")[0]["conflicts"]                      # statement shows it
assert not check("C09", 10, claim=20000, bills=["1090"], says="no")[0]["conflicts"]
assert not check("C27", claim=4000)[0]["conflicts"] and check("C27", claim=4000)[0]["action"] == "needs_check"
assert "challan" in check("C28", 10, says="yes")[1]                 # record unknown: ask for proof
assert "If the tax is not yet deposited" in check("C12", claim=7080)[1]  # buyer has not said either way
assert "As the tax is not yet deposited" in check("C09", 10, says="no")[1]
for reason in ("rounding", "bank_charges"):
    d, mail = check("C09", reason=reason)
    assert d["action"] == "needs_check" and "deposit it at" not in mail

# Hold, then act later
main.reset_state()
main.act("C01", main.Action(action="hold"))
assert get("C01")["tab"] == "vip_hold"
main.act("C01", main.Action(action="write_off"))
assert get("C01")["tab"] == "resolved"
print("All rule tests passed.")
