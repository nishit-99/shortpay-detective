import { useEffect, useState } from "react";
import { api, money } from "./api.js";
import { Badge, Button } from "./ui.jsx";

const SOURCE = {
  gemini: "Read by Gemini",
  saved: "Saved sample reading (not live AI)",
  not_read: "Not read yet",
};

function Section({ title, children }) {
  return (
    <section className="border-b border-slate-200 px-6 py-4">
      <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{title}</h3>
      {children}
    </section>
  );
}

export default function Drawer({ c, onClose, onChanged }) {
  const d = c.decision;
  const buyerText = c.edited_message ?? c.evidence.map((e) => e.text).join("\n");
  const [message, setMessage] = useState(c.draft_message);
  const [amount, setAmount] = useState(d.excess);
  const [useLink, setUseLink] = useState(["collect", "vip_hold"].includes(d.action));
  const [evidence, setEvidence] = useState(buyerText);
  const [note, setNote] = useState(null);
  const [link, setLink] = useState(null);
  const [busy, setBusy] = useState(false);
  const [held, setHeld] = useState(false);

  // Refresh the editable fields when the decision changes.
  useEffect(() => {
    setMessage(c.draft_message);
    setAmount(d.excess);
    setUseLink(["collect", "vip_hold"].includes(d.action));
  }, [c.draft_message, d.action, d.excess]);

  async function run(work) {
    setBusy(true);
    setNote(null);
    try {
      await work();
      await onChanged();
    } catch (e) {
      setNote({ bad: true, text: e.message });
    }
    setBusy(false);
  }

  const act = (action, body = {}) =>
    run(async () => {
      const r = await api(`/cases/${c.id}/action`, "POST", { action, ...body });
      setLink(r.payment_link);
      if (action === "hold") setHeld(true);
    });
  const outcome = (o) => run(() => api(`/cases/${c.id}/outcome`, "POST", { outcome: o }));
  const reread = () =>
    run(async () => {
      const r = await api(`/cases/${c.id}/read-with-ai`, "POST",
        evidence === buyerText ? {} : { message: evidence });
      setNote({ bad: !r.ok, text: r.info });
    });

  const dirty = evidence !== buyerText;  // note changed, but the AI has not read it yet
  const open = c.tab !== "sent" && c.tab !== "resolved";
  const canAsk = d.excess > 0 && ["collect", "vip_hold", "needs_check"].includes(d.action);
  const writeOff = () => {
    if (d.action !== "write_off" && d.excess > 0 &&
        !window.confirm(`Write off ${money(d.excess)}? You will stop asking the buyer for it.`)) return;
    act("write_off");
  };
  const certificate = () =>
    act("request_certificate", {
      message: `Please share the TDS certificate (Form 131) for ${c.invoices.map((i) => i.number).join(", ")}.`,
    });

  return (
    <div className="fixed inset-0 z-10 flex justify-end bg-navy/40" onClick={onClose}>
      <aside className="h-full w-full max-w-xl overflow-y-auto bg-white shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <header className="sticky top-0 flex items-start justify-between gap-3 bg-navy px-6 py-4 text-white">
          <div>
            <p className="text-xs text-blue-200">{c.id} · {c.buyer.name}{d.vip ? " · VIP" : ""}</p>
            <h2 className="text-lg font-bold">{d.headline}</h2>
            <div className="mt-1"><Badge c={c} /></div>
          </div>
          <button onClick={onClose} aria-label="Close" className="text-2xl leading-none text-blue-200">×</button>
        </header>

        <Section title="The signal: less money arrived">
          <table className="w-full text-sm">
            <tbody>
              {[["Original fee", d.fee],
                ["+ GST (18% of fee)", d.billed - d.fee],
                ["= Final bill", d.billed, true],
                ["− TDS (2% of fee, not of GST)", d.correct_tds],
                ["= Should reach your bank", d.billed - d.correct_tds, true],
                ["Actually received", d.paid],
                ["Gap to explain", d.billed - d.correct_tds - d.paid, true]].map(([label, value, bold]) => (
                <tr key={label} className={bold ? "border-t border-slate-300 font-bold" : ""}>
                  <td className="py-1">{label}</td>
                  <td className="py-1 text-right tabular-nums">{money(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-sm">Bills: {c.invoices.map((i) => `${i.number} (fee ${money(i.fee)} + GST ${money(i.gst)})`).join(", ")}</p>
          <p className="text-sm text-slate-600">Bank transfer ID {c.payment.utr} · {c.payment.date}</p>
          <p className="mt-1 rounded bg-slate-900 px-2 py-1 font-mono text-xs text-green-300">{c.payment.bank_note}</p>
          <p className="mt-1 text-sm text-slate-600">Tax showing in your tax statement (Form 168): <b>{{ yes: "yes", no: "not yet", unknown: "not checked" }[c.tds_deposit_status]}</b> <span className="text-xs">(sample data)</span></p>
        </Section>

        <Section title={`Buyer's ${c.evidence[0]?.type || "message"}`}>
          <textarea value={evidence} onChange={(e) => setEvidence(e.target.value)} rows={3} disabled={!open}
            placeholder="No message from the buyer" className="w-full rounded-lg border border-slate-300 p-2 text-sm" />
          <div className="mt-2 flex items-center justify-between">
            <span className="text-xs text-slate-500">Try editing it, then let the AI read it again.</span>
            <Button onClick={reread} disabled={busy || !open}>{busy ? "Working…" : "Read with AI"}</Button>
          </div>
          {note && <p className={`mt-2 text-sm ${note.bad ? "text-red-600" : "text-emerald-700"}`}>{note.text}</p>}
        </Section>

        <Section title="What the AI read">
          <div className="flex flex-wrap gap-2 text-sm">
            <span className="rounded bg-blue-50 px-2 py-1">Reason: <b>{c.reading.reason.replace("_", " ")}</b></span>
            {c.reading.claimed_amount != null && <span className="rounded bg-blue-50 px-2 py-1">Buyer says: <b>{money(c.reading.claimed_amount)}</b></span>}
            {c.reading.stated_tax_rate != null && <span className="rounded bg-blue-50 px-2 py-1">Tax rate stated: <b>{c.reading.stated_tax_rate}%</b></span>}
            {["yes", "no"].includes(c.reading.stated_deposit) && <span className="rounded bg-blue-50 px-2 py-1">Says tax deposited: <b>{c.reading.stated_deposit}</b></span>}
            <span className="rounded bg-blue-50 px-2 py-1">Confidence: <b>{Math.round(c.reading.confidence * 100)}%</b></span>
          </div>
          {c.reading.quote && <p className="mt-2 border-l-4 border-brand pl-3 text-sm italic">“{c.reading.quote}”</p>}
          <p className="mt-1 text-xs text-slate-500">{SOURCE[c.reading.source]}</p>
        </Section>

        <Section title="Why this action (a fixed rule would only say “short paid”)">
          <ul className="list-disc space-y-1 pl-5 text-sm">{d.why.map((w) => <li key={w}>{w}</li>)}</ul>
          {c.tds_deposit_status === "yes" && ["wrong_rate", "gst_base"].includes(d.pattern) && (
            <p className="mt-3 rounded-lg bg-teal-50 p-3 text-sm font-semibold text-teal-900">Extra tax is your credit; the buyer doesn't owe it.</p>
          )}
          {c.next_bill_note && <p className="mt-3 rounded-lg bg-teal-50 p-3 text-sm text-teal-900"><b>Learned:</b> {c.next_bill_note}</p>}
        </Section>

        {open && (
          <Section title="You decide. Nothing goes out without your approval">
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={8}
              className="w-full rounded-lg border border-slate-300 p-2 text-sm" />
            {canAsk && (
              <div className="mt-2 flex flex-wrap items-center gap-3 text-sm">
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={useLink} onChange={(e) => setUseLink(e.target.checked)} />
                  Add Razorpay Payment Link (simulated)
                </label>
                {useLink && (
                  <label className="flex items-center gap-1">₹
                    <input type="number" min="1" max={d.excess} value={amount} onChange={(e) => setAmount(e.target.value)}
                      className="w-28 rounded border border-slate-300 px-2 py-1" />
                  </label>
                )}
              </div>
            )}
            {dirty && <p className="mt-2 text-sm font-semibold text-amber-700">You changed the buyer's note. Click “Read with AI” first, so this email matches it.</p>}
            {held && <p className="mt-2 text-sm text-purple-700">On hold. Nothing was sent.</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {d.action !== "write_off" && (
                <Button kind="primary" disabled={busy || dirty}
                  onClick={() => act("approve_send", { message, payment_link: canAsk && useLink, amount: canAsk && useLink ? Number(amount) || 0 : 0 })}>
                  Approve & send
                </Button>
              )}
              <Button kind={d.action === "write_off" ? "primary" : "ghost"} disabled={busy || dirty} onClick={writeOff}>Write off</Button>
              <Button disabled={busy || dirty} onClick={certificate}>Request tax certificate only</Button>
              <Button disabled={busy || dirty || (c.tab === "vip_hold" && d.action !== "vip_hold")} onClick={() => act("hold")}>Hold</Button>
            </div>
          </Section>
        )}

        {c.tab === "sent" && (
          <Section title="Simulate buyer outcome">
            {link && <p className="mb-2 break-all text-sm">Fake payment link: <span className="text-brand">{link}</span></p>}
            <p className="mb-2 text-sm text-slate-600">Nothing was really sent. Choose what the buyer does next.</p>
            <div className="flex flex-wrap gap-2">
              <Button kind="primary" disabled={busy || !c.asked} onClick={() => outcome("paid_via_link")}>Paid via link</Button>
              <Button disabled={busy} onClick={() => outcome("valid_proof_sent")}>Valid tax proof sent</Button>
              <Button disabled={busy} onClick={() => outcome("buyer_disputed")}>Buyer disputed</Button>
            </div>
          </Section>
        )}

        {c.tab === "resolved" && <Section title="Closed"><p className="text-sm">No further action needed.</p></Section>}
      </aside>
    </div>
  );
}
