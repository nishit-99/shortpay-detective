"""Plain rules: do the maths, combine it with what the AI read, pick one action."""
import re

TDS_RATE = 0.02  # assumption: technical services

def rupees(x):
    return f"₹{x:,.0f}"

def find_conflicts(case, reading, fee, billed, held, excess, correct_tds, pattern):
    """Things the buyer says that the bill, bank or tax record contradicts. Each has a reason and an email line."""
    found = []
    reason, claim = reading["reason"], reading["claimed_amount"]
    rate, says = reading.get("stated_tax_rate"), reading.get("stated_deposit")  # older readings lack these
    near = lambda x, y: abs(x - y) <= 1

    # 1. The note names a bill that this payment is not for.
    ours = [re.sub(r"\D", "", i["number"]) for i in case["invoices"]]
    named = [n for n in reading.get("invoice_numbers", []) if re.search(r"\d", n)]
    other = [n for n in named if re.sub(r"\D", "", n) not in ours]
    if other:
        bills = ", ".join(i["number"] for i in case["invoices"])
        found.append({"headline": "The note mentions a different bill",
                      "why": f"The buyer mentions {', '.join(other)}, but this payment is against {bills}.",
                      "ask": f"Your message mentions {', '.join(other)}, but we have matched this payment to {bills}. "
                             "Could you please confirm which bill it is for, with a break-up of the deduction?"})

    # 2. The tax rate they state does not explain the money held.
    if rate is not None:
        by_note = [fee * rate / 100, billed * rate / 100]
        fits = any(near(held, x) for x in by_note)
        # 2% stated correctly, with a separate deduction on top, is not a contradiction
        other_cut = abs(rate - TDS_RATE * 100) < 0.01 and excess > 1 and (
            pattern == "other" or reason in ("penalty", "bank_charges", "rounding", "unclear"))
        with_claim = claim is not None and any(near(held - claim, x) for x in by_note)
        if not (fits or other_cut or with_claim):
            pct = f"{held / fee * 100:.3g}%"
            found.append({"headline": "Stated tax rate does not match the money",
                          "why": f"The buyer says {rate:g}% tax, but {rupees(held)} was held, which is {pct} of the "
                                 "fee. The message and the money disagree.",
                          "ask": f"Your message mentions tax at {rate:g}%, but the amount held is {rupees(held)}, which "
                                 f"is {pct} of the {rupees(fee)} fee. Our service attracts 2%, which is "
                                 f"{rupees(correct_tds)}. Could you please confirm the rate you applied, the amount "
                                 "deducted as tax and how much has been deposited?"})

    # 3. The tax amount they state is not what was held.
    if reason == "tds" and claim is not None and pattern != "other" and not (near(claim, held) or near(claim, excess)):
        found.append({"headline": "Stated tax amount does not match the money",
                      "why": f"The buyer says {rupees(claim)} was deducted as tax, but {rupees(held)} was held.",
                      "ask": f"Your message mentions {rupees(claim)} as tax, but the amount held is {rupees(held)}. "
                             "Could you please send a break-up of the difference?"})

    # 4. The buyer's word on the deposit against the merchant's tax statement (Form 168). The statement only updates
    #    after the buyer files its quarterly report, so "no" means "not showing yet", never "not paid".
    record = case["tds_deposit_status"]
    if pattern in ("wrong_rate", "gst_base") and (says, record) == ("yes", "no"):
        found.append({"headline": "Buyer says tax is deposited: ask for proof",
                      "why": "The buyer says the tax is deposited, but it is not showing in your tax statement yet. The "
                             "statement can lag by months, so get proof before asking for the money.",
                      "ask": f"You mention that the {rupees(held)} tax is already deposited. It is not showing in our tax "
                             "statement (Form 168) yet, which can take time. Could you please share the challan?"})
    elif pattern in ("wrong_rate", "gst_base") and (says, record) == ("no", "yes"):
        found.append({"headline": "Tax statement and message disagree",
                      "why": "The buyer says the tax is not deposited, but your tax statement already shows it.",
                      "ask": f"You mention that the {rupees(held)} tax is not deposited yet, but our tax statement (Form 168) "
                             "already shows it. Could you please check and confirm?"})
    return found

def decide(case, buyer, reading, settings, memory):
    fee = sum(i["fee"] for i in case["invoices"])
    billed = sum(i["total"] for i in case["invoices"])
    paid = case["payment"]["amount"]
    held = billed - paid
    correct_tds = round(fee * TDS_RATE)
    excess = held - correct_tds
    vip = buyer["annual_billing"] >= settings["vip_threshold"]
    dep = case["tds_deposit_status"]
    reason, claim, conf = reading["reason"], reading["claimed_amount"], reading["confidence"]

    wrong_rate = abs(held - fee * 0.10) <= 1
    on_gst = abs(held - billed * TDS_RATE) <= 1 and excess > 1
    pattern = "correct_tds" if abs(excess) <= 1 else "wrong_rate" if wrong_rate else \
              "gst_base" if on_gst else "other"

    # A penalty can happen to total exactly 10%. If the buyer's own figure explains the gap, believe the text.
    if reason == "penalty" and claim is not None and abs(claim - excess) <= 1:
        pattern, wrong_rate = "other", False

    # Where the buyer's words contradict the records, a person decides.
    conflicts = find_conflicts(case, reading, fee, billed, held, excess, correct_tds, pattern)
    # "Rounding" or "bank charges" cannot explain a gap that is exactly a tax mistake, nor can a penalty.
    disagree = pattern in ("wrong_rate", "gst_base") and reason in ("penalty", "unclear", "rounding", "bank_charges")

    why, collect = [], 0
    def result(action, headline):
        return {"action": action, "headline": headline, "why": why, "pattern": pattern,
                "billed": billed, "paid": paid, "held": held, "correct_tds": correct_tds,
                "excess": max(excess, 0), "collectable": collect, "vip": vip, "confidence": conf,
                "fee": fee, "reason": reason, "deposit": dep,
                "quote": reading["quote"], "certificate_promised": reading["certificate_promised"],
                "stated_deposit": reading.get("stated_deposit"),
                "conflicts": conflicts, "disagree": disagree}

    why.append(f"Billed {rupees(billed)}, received {rupees(paid)}, so {rupees(held)} was held back.")
    why.append(f"Correct TDS is 2% of the {rupees(fee)} fee = {rupees(correct_tds)}.")

    if reading["source"] == "not_read":
        why.append("The message changed and the AI has not read it yet.")
        return result("needs_check", "New message: please check")
    if conflicts:
        collect = max(excess, 0)
        why.extend(c["why"] for c in conflicts)
        return result("needs_check", conflicts[0]["headline"])
    if excess < -1:
        why.append("Less was held than the expected TDS.")
        return result("needs_check", "Amount does not fit: please check")
    if pattern == "correct_tds":
        if reason in ("penalty", "unclear") and conf > 0:
            why.append("The amount matches TDS, but the message suggests another reason.")
            return result("needs_check", "Numbers and message disagree")
        why.append("The gap is exactly the correct TDS. Nothing to chase.")
        return result("get_proof", "Get the TDS certificate")

    small_vip = vip and excess <= settings["writeoff_threshold"]
    # Text and numbers disagree -> a person decides. A fixed rule cannot see this.
    if disagree and not (small_vip and reason in ("rounding", "bank_charges")):
        collect = excess
        why.append("The amount looks like a TDS mistake, but the message says something else.")
        return result("needs_check", "Numbers and message disagree")

    if pattern in ("wrong_rate", "gst_base"):
        label = "10% was held instead of 2%" if wrong_rate else "TDS was taken on GST as well"
        why.append(label + f": {rupees(excess)} extra.")
        if small_vip:
            why.append("Important buyer and tiny amount: chasing costs more than it returns.")
            return result("write_off", "Tiny gap: suggest write-off")
        if dep == "yes":
            why.append("Your tax statement shows the tax is deposited, so it counts as your tax credit. Don't chase it as lost money.")
            if excess <= settings["writeoff_threshold"]:
                return result("write_off", "Tiny gap already deposited: close it")
            return result("fix_next_time", "Ask them to use the right TDS next time")
        collect = excess
        if dep == "unknown":
            why.append("We don't know yet if the tax was deposited.")
            return result("needs_check", "Check whether the TDS was deposited")
        why.append("The buyer says the tax is not deposited yet, so they can still correct it."
                   if reading.get("stated_deposit") == "no" else
                   "The tax is not showing in your tax statement yet, so the buyer may still be able to correct it.")
    else:
        if reason in ("bank_charges", "rounding", "tds") and small_vip:
            why.append(f"{rupees(excess)} extra from an important buyer: not worth chasing.")
            return result("write_off", "Tiny gap: suggest write-off")
        collect = excess
        if reason == "unclear" or reason == "none" or conf < settings["min_confidence"]:
            why.append("No clear reason was found in the buyer's text.")
            return result("needs_check", "Reason unclear: please check")
        if claim is not None and abs(claim - excess) > 1:
            why.append(f"The buyer mentions {rupees(claim)}, but the unexplained gap is {rupees(excess)}.")
            return result("needs_check", "Buyer's figure does not add up")
        if small_vip:
            return result("write_off", "Tiny gap: suggest write-off")
        why.append(f"The buyer's text shows a deduction ({reason.replace('_', ' ')}) that has no approval on record.")

    if conf < settings["min_confidence"]:
        return result("needs_check", "Low confidence: please check")
    if memory.get("disputes"):
        why.append("This buyer disputed an earlier follow-up, so a person should review first.")
        return result("needs_check", "Buyer disputed before")
    if vip:
        why.append("Important buyer: decide personally before asking for money.")
        return result("vip_hold", "VIP: review before chasing")
    return result("collect", f"Ask for the missing {rupees(collect)}")

def draft(case, buyer, d):
    """Built from this case's own facts. The rules supply every number, so none can be invented."""
    nums = ", ".join(i["number"] for i in case["invoices"])
    said = case.get("edited_message")
    if said is None:
        said = " ".join(e["text"] for e in case["evidence"])
    quote = d["quote"]
    quote = quote if quote and quote in said else ""   # only quote words the buyer really wrote
    held, tds, gap, fee = d["held"], d["correct_tds"], d["excess"], d["fee"]
    dep = d["deposit"]

    opening = (f"Hi {buyer['name']} team,\n\nThank you for your payment of {rupees(d['paid'])} "
               f"(UTR {case['payment']['utr']}) against {nums}, billed at {rupees(d['billed'])}. ")
    mistake = {"wrong_rate": f"TDS of {rupees(held)} (10%) was held. Our service attracts 2% of the {rupees(fee)} fee, "
                             f"which is {rupees(tds)}.",
               "gst_base": f"TDS of {rupees(held)} was worked out on the amount including GST. It applies to the "
                           f"{rupees(fee)} fee only, which is {rupees(tds)}."}.get(d["pattern"])

    if d["conflicts"]:
        body = " ".join(c["ask"] for c in d["conflicts"])
    elif d["action"] == "get_proof":
        ask = ("Thank you for confirming the certificate will follow. Please send Form 131 once it is issued."
               if d["certificate_promised"] else
               "Could you please confirm this is TDS and share Form 131 once it is issued?")
        body = f"We have noted {rupees(held)} as TDS at 2% of the fee. No further payment is due. {ask}"
    elif d["action"] == "fix_next_time":
        body = (f"{mistake} As the tax is already deposited, we are not asking you to repay it. "
                "Please use 2% of the fee on future bills, and share Form 131 for this one.")
    elif d["action"] == "write_off":
        why = {"bank_charges": "bank charges", "rounding": "rounding"}.get(d["reason"], "the TDS calculation")
        body = (f"There is a small difference due to {why}. We are closing it this time, so nothing is needed "
                "from you. Please transfer the full expected amount on future bills.")
    elif mistake and not d["disagree"]:
        if dep == "no":
            if d["stated_deposit"] == "no":
                body = (f"{mistake} As the tax is not yet deposited, could you please deposit it at the correct "
                        f"figure and transfer the difference of {rupees(gap)}?")
            else:
                body = (f"{mistake} If the tax is not yet deposited, could you please deposit the correct figure and "
                        f"transfer the difference of {rupees(gap)}? If it is already deposited, please share the "
                        "challan instead.")
        else:
            ask = {"yes": "You mention it is already deposited. Could you please share the challan?",
                   "no": "You mention it is not deposited yet. Could you please confirm this?"}.get(
                d["stated_deposit"], "Could you please tell us whether this tax has already been deposited?")
            body = f"{mistake} {ask} That decides how we settle the difference of {rupees(gap)}."
    elif d["action"] == "needs_check" or d["reason"] != "penalty":
        heard = f"You mentioned \"{quote}\", but we could not match it to the amount. " if quote else ""
        body = (f"After 2% TDS ({rupees(tds)}), there is a difference of {rupees(gap)}. {heard}"
                "Could you please send us a line-by-line break-up so we can reconcile it together?")
    else:
        heard = f"You mentioned \"{quote}\". " if quote else ""
        body = (f"After 2% TDS ({rupees(tds)}), a further {rupees(gap)} was deducted. {heard}"
                "We do not have an agreed record of this deduction. Could you please share the approval or "
                "contract clause, or transfer the balance?")
    if d["vip"] and d["action"] == "vip_hold":
        body += " We value our association and are happy to discuss this on a quick call."
    return opening + body + "\n\nRegards,\nPriya, Kestrel IT Services"
