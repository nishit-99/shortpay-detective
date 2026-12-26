"""REST API. Everything lives in memory; Reset or a restart restores the seed data."""
import copy, json, uuid
from contextvars import ContextVar
from typing import Literal, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from . import ai, engine

SEED = json.loads((ai.ROOT / "data" / "seed.json").read_text(encoding="utf-8"))
DEFAULTS = {"vip_threshold": 4000000, "min_confidence": 0.7, "writeoff_threshold": 500}
# Each browser gets its own copy of the demo, so two reviewers don't disturb each other.
SESSIONS = {}
CURRENT = ContextVar("session", default="local")

def fresh_state():
    return {"cases": {c["id"]: copy.deepcopy(c) for c in SEED["cases"]},
            "buyers": {b["id"]: b for b in SEED["buyers"]},
            "settings": dict(DEFAULTS), "memory": {}, "log": []}

def session():
    sid = CURRENT.get()
    if sid not in SESSIONS:
        if len(SESSIONS) >= 200:          # keep memory small: drop the oldest
            SESSIONS.pop(next(iter(SESSIONS)))
        SESSIONS[sid] = fresh_state()
    return SESSIONS[sid]

def reset_state():
    SESSIONS[CURRENT.get()] = fresh_state()

app = FastAPI(title="Short-Pay Detective")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def per_visitor(request: Request, call_next):
    sid = request.cookies.get("sid") or uuid.uuid4().hex
    CURRENT.set(sid)
    response = await call_next(request)
    response.set_cookie("sid", sid, httponly=True, samesite="lax", max_age=86400)
    return response

def get_case(cid):
    if cid not in session()["cases"]:
        raise HTTPException(404, "No such case")
    return session()["cases"][cid]

def view(c):
    buyer = session()["buyers"][c["buyer_id"]]
    memory = session()["memory"].get(c["buyer_id"], {})
    reading = ai.current_reading(c)
    d = engine.decide(c, buyer, reading, session()["settings"], memory)
    state = c.get("state")  # None -> "sent" -> "resolved"
    tab = "vip_hold" if state == "held" else state or {"collect": "ready", "get_proof": "ready", "fix_next_time": "ready",
                    "needs_check": "needs_check", "vip_hold": "vip_hold",
                    "write_off": "write_off"}[d["action"]]
    note = None
    if memory.get("wrong_tds"):
        nxt = 100000
        note = (f"Add to next bill: 'Please deduct TDS at 2% on the fee only. "
                f"On a {engine.rupees(nxt)} fee, transfer {engine.rupees(nxt * 1.18 - nxt * .02)}.'")
    public = {k: v for k, v in c.items() if k not in ("truth", "saved_reading", "state")}
    return {**public, "buyer": buyer, "buyer_memory": memory, "reading": reading, "decision": d,
            "tab": tab, "draft_message": engine.draft(c, buyer, d), "next_bill_note": note}

@app.get("/api/cases")
def list_cases():
    rows = [view(c) for c in session()["cases"].values()]
    order = {"ready": 0, "vip_hold": 1, "needs_check": 2, "write_off": 3, "sent": 4, "resolved": 5}
    return sorted(rows, key=lambda r: (order[r["tab"]], -r["decision"]["collectable"]))

@app.get("/api/cases/{cid}")
def one_case(cid: str):
    return view(get_case(cid))

@app.get("/api/summary")
def summary():
    rows = list_cases()
    open_ = [r for r in rows if r["tab"] != "resolved"]
    truth = SEED["cases"]
    fresh = [engine.decide(c, session()["buyers"][c["buyer_id"]], ai.current_reading(c), DEFAULTS, {})["action"]
             for c in truth]
    expect = [t["truth"]["action"] for t in truth]
    # For a VIP the engine holds a chase for review; that still counts as "collect".
    match = sum(a == e or (a == "vip_hold" and e == "collect") for a, e in zip(fresh, expect))
    return {
        "fixed_rule": {"alerts": len(truth), "amount_flagged": sum(r["decision"]["held"] for r in rows)},
        "ours": {"to_collect_cases": sum(r["decision"]["action"] in ("collect", "vip_hold") for r in open_),
                 "amount_collectable": sum(r["decision"]["collectable"] for r in open_
                                           if r["decision"]["action"] in ("collect", "vip_hold")),
                 "needs_check": sum(r["tab"] == "needs_check" for r in rows)},
        "recovered": sum(r.get("recovered", 0) for r in session()["cases"].values()),
        "tabs": {t: sum(r["tab"] == t for r in rows)
                 for t in ["ready", "needs_check", "vip_hold", "write_off", "sent", "resolved"]},
        "answer_key": {"matched": match, "total": len(truth)},
    }

class Action(BaseModel):
    action: Literal["approve_send", "request_certificate", "hold", "write_off"]
    message: str = ""
    amount: float = Field(0, ge=0)
    payment_link: bool = False

@app.post("/api/cases/{cid}/action")
def act(cid: str, a: Action):
    c = get_case(cid)
    if c.get("state") not in (None, "held"):
        raise HTTPException(409, "This case was already actioned")
    d = view(c)["decision"]
    link = None
    if a.action == "approve_send":
        if not a.message.strip():
            raise HTTPException(422, "Message is empty")
        if a.payment_link:
            if not 0 < a.amount <= d["excess"]:
                raise HTTPException(422, f"Link amount must be between 1 and {d['excess']}")
            link = f"https://pay.example.com/{cid}?amt={a.amount:.0f}"
        c["asked"] = a.amount if a.payment_link else 0
    c["state"] = {"approve_send": "sent", "request_certificate": "sent",
                  "hold": "held", "write_off": "resolved"}[a.action]
    session()["log"].append({"case": cid, "buyer": session()["buyers"][c["buyer_id"]]["name"], "event": a.action,
                     "learned": None})
    return {"case": view(c), "payment_link": link, "simulated": True}

class Outcome(BaseModel):
    outcome: Literal["paid_via_link", "valid_proof_sent", "buyer_disputed"]

@app.post("/api/cases/{cid}/outcome")
def outcome(cid: str, o: Outcome):
    c = get_case(cid)
    if c.get("state") != "sent":
        raise HTTPException(409, "Send a follow-up first")
    if o.outcome == "paid_via_link" and not c.get("asked"):
        raise HTTPException(409, "No payment link was sent for this case")
    before = view(c)["decision"]
    m = session()["memory"].setdefault(c["buyer_id"], {})
    if o.outcome == "paid_via_link":
        c["state"], c["recovered"] = "resolved", c["asked"]
        m["paid"] = m.get("paid", 0) + 1
        learned = "Buyer pays when asked."
    elif o.outcome == "valid_proof_sent":
        c["state"] = "resolved"
        m["proof"] = m.get("proof", 0) + 1
        learned = "Buyer provides valid proof."
    else:
        c["state"] = None
        c.pop("asked", None)
        m["disputes"] = m.get("disputes", 0) + 1
        learned = "Buyer disputes. Their other chase cases now need your review."
    if before["pattern"] in ("wrong_rate", "gst_base"):
        m["wrong_tds"] = True
        learned += " Next bill will state the exact TDS."
    session()["log"].append({"case": cid, "buyer": session()["buyers"][c["buyer_id"]]["name"], "event": o.outcome,
                     "learned": learned})
    return view(c)

class Reread(BaseModel):
    message: Optional[str] = Field(None, max_length=2000)

@app.post("/api/cases/{cid}/read-with-ai")
def reread(cid: str, body: Reread):
    c = get_case(cid)
    if body.message is not None:
        c["edited_message"] = body.message
    ok, info = ai.read_with_gemini(c)
    return {"ok": ok, "info": info, "case": view(c)}

@app.get("/api/log")
def log():
    return session()["log"]

class Settings(BaseModel):
    vip_threshold: float = Field(ge=0)
    min_confidence: float = Field(ge=0, le=1)
    writeoff_threshold: float = Field(ge=0, le=10000)

@app.get("/api/settings")
def get_settings():
    return session()["settings"]

@app.put("/api/settings")
def put_settings(s: Settings):
    session()["settings"] = s.model_dump()
    return session()["settings"]

@app.post("/api/reset")
def reset():
    reset_state()
    return {"ok": True}

# The built screens. This must stay last so it does not hide the /api routes.
STATIC = ai.ROOT / "static"
if STATIC.exists():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="screens")
