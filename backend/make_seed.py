"""Writes data/seed.json: 28 FAKE short-pay cases. Run again only if you edit cases."""
import json, pathlib
from datetime import date, timedelta

# id: (name, VIP by yearly billing in rupees, past note)
B = {
 "B01": ("Aster Logistics", 900000, "Usually pays correctly"),
 "B02": ("Bluepeak Foods", 1400000, "Usually pays correctly"),
 "B03": ("Cedarline Clinics", 700000, "New buyer"),
 "B04": ("Dhruva Textiles", 1100000, "Has mixed up TDS rates before"),
 "B05": ("Everest Packaging", 800000, "Slow to reply"),
 "B06": ("Falconridge Realty", 1200000, "Often deducts first, explains later"),
 "B07": ("Greenfield Agro", 600000, "New buyer"),
 "B08": ("Harbor Auto Parts", 1000000, "Sends one transfer for many bills"),
 "B09": ("Indus Learning", 500000, "Usually pays correctly"),
 "B10": ("Jupiter Pharma", 6500000, "Largest account"),
 "B11": ("Kaveri Retail", 4800000, "Large, long-standing account"),
 "B12": ("Lotus Insurance Brokers", 5200000, "Large account"),
 "B13": ("Meridian Engineering", 900000, "Messages are often unclear"),
 "B14": ("Nimbus Hospitality", 750000, "Slow to reply"),
}

cases = []
def add(cat, action, buyer, fees, deducted, note, msg=None, kind="email", dep="unknown",
        reason="none", claim=None, cert=False, conf=0.95, quote="", named=None):
    n = len(cases) + 1
    invs, total = [], 0
    for i, fee in enumerate(fees):
        gst = round(fee * 0.18)
        d = date(2026, 11, 2) + timedelta(days=(n + i) % 25)
        invs.append({"number": f"KST-{1000 + n * 10 + i}", "fee": fee, "gst": gst,
                     "total": fee + gst, "date": d.isoformat()})
        total += fee + gst
    nums = [x["number"] for x in invs]
    fill = lambda s: s.format(a=nums[0], b=nums[1] if len(nums) > 1 else "", c=nums[2] if len(nums) > 2 else "")
    cases.append({
        "id": f"C{n:02d}", "buyer_id": buyer, "invoices": invs,
        "payment": {"amount": total - deducted, "utr": f"FAKEUTR2026{n:05d}",
                    "date": (date(2026, 12, 1) + timedelta(days=n % 20)).isoformat(),
                    "bank_note": fill(note)},
        "evidence": [{"type": kind, "from": f"accounts@{B[buyer][0].split()[0].lower()}.example",
                      "text": fill(msg)}] if msg else [],
        "tds_deposit_status": dep,
        "saved_reading": {"reason": reason, "claimed_amount": claim, "certificate_promised": cert,
                          "confidence": conf, "quote": fill(quote),
                          "invoice_numbers": [fill(named)] if named else []},
        "truth": {"category": cat, "action": action},
    })

# 1) Correct TDS: 2% of the fee. Get the certificate, do not chase money.
for buyer, fee, msg, cert, q in [
    ("B01", 100000, "Paid after TDS @2% on basic value. Form 131 will follow after quarterly filing.", True, "TDS @2% on basic value"),
    ("B02", 250000, "Net of 2% TDS. Certificate to follow.", True, "Net of 2% TDS"),
    ("B09", 80000, None, False, ""),
    ("B10", 400000, "Released after statutory deduction.", False, "after statutory deduction"),
    ("B03", 150000, "TDS deducted as applicable, we will share the certificate.", True, "TDS deducted as applicable"),
    ("B14", 60000, None, False, ""),
]:
    add("correct_tds", "get_proof", buyer, [fee], round(fee * .02), "NEFT {a} NET", msg, dep="yes",
        reason="tds" if msg else "none", claim=round(fee * .02) if msg else None, cert=cert, quote=q,
        conf=0.95 if msg else 0.9)

# 2) 10% instead of 2%
for buyer, fee, dep, msg in [
    ("B04", 100000, "no", "We have held 10% TDS u/s professional fees. Challan not yet paid."),
    ("B04", 75000, "no", "TDS 10% applied on your bill {a}. Deposit is due next month."),
    ("B07", 200000, "no", "Deducted tax at 10 percent. Not deposited yet."),
    ("B05", 120000, "yes", "TDS at 10% has already been deposited with the government."),
    ("B14", 90000, "yes", "10% TDS deducted and challan paid. Cannot reverse now."),
]:
    add("wrong_rate", "collect" if dep == "no" else "fix_next_time", buyer, [fee], round(fee * .10),
        "IMPS {a} LESS TDS", msg, dep=dep, reason="tds", claim=round(fee * .10),
        quote="10 percent" if "percent" in msg else "10%")

# 3) TDS taken on the GST-inclusive total
for buyer, fee, dep in [("B02", 300000, "no"), ("B03", 500000, "no"), ("B09", 200000, "yes")]:
    ded = round(fee * 1.18 * .02)
    add("gst_base", "collect" if dep == "no" else ("fix_next_time" if ded - fee * .02 > 500 else "write_off"),
        buyer, [fee], ded, "NEFT {a} TDS ADJ",
        f"TDS of Rs {ded} deducted at 2% on the invoice value including GST.", dep=dep,
        reason="tds", claim=ded, quote="including GST")

# 4) Deductions nobody approved (correct TDS is also taken)
for buyer, fee, cut, kind, msg, q in [
    ("B06", 150000, 12000, "debit note", "Debit note: Rs 12000 penalty for delayed ticket resolution in Nov. TDS 2% also deducted.", "penalty for delayed ticket resolution"),
    ("B05", 90000, 5000, "email", "We have cut Rs 5000 as damages for a damaged router. TDS 2% as usual.", "damages for a damaged router"),
    ("B07", 110000, 7500, "email", "Holding back 7500 since onsite engineer was absent two days. Balance paid after TDS.", "engineer was absent"),
    ("B12", 200000, 20000, "email", "Applied 10% late delivery penalty of Rs 20000 as per our internal policy, plus 2% TDS.", "late delivery penalty"),
]:
    add("unapproved", "collect", buyer, [fee], round(fee * .02) + cut, "NEFT {a} ADJ", msg, kind=kind,
        dep="yes", reason="penalty", claim=cut, quote=q, conf=0.92)

# 5) One transfer for several bills
add("bundled", "get_proof", "B08", [50000, 70000, 30000], 3000, "RTGS {a} {b} {c} NET TDS",
    "One transfer for {a}, {b}, {c}. 2% TDS deducted on each.", dep="yes", reason="tds", claim=3000,
    cert=True, quote="2% TDS deducted on each")
add("bundled", "collect", "B08", [40000, 60000], 10000, "NEFT MULTI INV",
    "Clearing {a} and {b} together. TDS 10% held, not yet deposited.", dep="no", reason="tds",
    claim=10000, quote="10% held")
add("bundled", "collect", "B01", [80000, 100000], 3600 + 6000, "IMPS 2 BILLS",
    "Paid {a} and {b}. TDS 2% cut. Also Rs 6000 penalty on {b} for downtime.", dep="yes",
    reason="penalty", claim=6000, quote="penalty on {b} for downtime", named="{b}", conf=0.9)

# 6) Tiny gap from an important buyer (on top of correct TDS)
for buyer, fee, extra, msg, reason, q in [
    ("B10", 300000, 236, "Bank charges of 236 adjusted.", "bank_charges", "Bank charges"),
    ("B11", 180000, 180, "Rounded off the payment.", "rounding", "Rounded off"),
    ("B12", 100000, 360, "TDS computed on gross bill value.", "tds", "gross bill value"),
]:
    add("tiny_vip", "write_off", buyer, [fee], round(fee * .02) + extra, "NEFT {a}", msg, dep="yes",
        reason=reason, claim=extra if reason != "tds" else round(fee * .02) + extra, quote=q, conf=0.9)

# 7) Vague or conflicting: a person must check
add("unclear", "needs_check", "B13", [130000], 15000, "NEFT PART PMT",
    "Some amount adjusted against old issues, will discuss.", reason="unclear", conf=0.3,
    quote="adjusted against old issues")
add("unclear", "needs_check", "B13", [100000], 10000, "IMPS {a}",
    "The 10000 held is for the SLA issue we raised, not tax.", dep="no", reason="penalty",
    claim=10000, quote="not tax", conf=0.85)
add("unclear", "needs_check", "B14", [200000], 9000, "NEFT ADJ",
    "TDS deducted, Rs 4000. Rest as discussed with your team.", reason="unclear", claim=4000,
    conf=0.4, quote="as discussed with your team")
add("unclear", "needs_check", "B11", [250000], 25000, "RTGS {a} LESS AMT", None, conf=0.2)

out = pathlib.Path(__file__).parent / "data" / "seed.json"
out.write_text(json.dumps({"note": "All data is synthetic.", "buyers": [
    {"id": k, "name": v[0], "annual_billing": v[1], "history": v[2]} for k, v in B.items()],
    "cases": cases}, indent=1))
print(len(cases), "cases written")
