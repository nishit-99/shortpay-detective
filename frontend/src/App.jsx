import { useCallback, useEffect, useState } from "react";
import { api, money } from "./api.js";
import Drawer from "./Drawer.jsx";
import Settings from "./Settings.jsx";
import { Badge, Button } from "./ui.jsx";

const TABS = [["all", "All"], ["ready", "Ready to send"], ["needs_check", "Needs check"], ["vip_hold", "VIP / Hold"],
  ["write_off", "Suggested write-off"], ["sent", "Sent"], ["resolved", "Resolved"], ["demo", "Demo cases"]];

// The five cases walked through in the demo video.
const DEMO_IDS = ["C15", "C02", "C22", "C07", "C08"];

const EVENTS = {
  approve_send: "Follow-up approved", request_certificate: "Certificate requested", hold: "Put on hold",
  write_off: "Written off", paid_via_link: "Buyer paid via link", valid_proof_sent: "Buyer sent tax proof",
  buyer_disputed: "Buyer disputed",
};

function Stat({ label, value, sub }) {
  return (
    <div className="rounded-xl bg-white p-4 shadow-sm">
      <p className="text-xs font-semibold uppercase text-slate-500">{label}</p>
      <p className="text-2xl font-bold text-navy">{value}</p>
      <p className="text-xs text-slate-500">{sub}</p>
    </div>
  );
}

export default function App() {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("all");
  const [selected, setSelected] = useState(null);
  const [showSettings, setShowSettings] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [cases, summary, log] = await Promise.all([api("/cases"), api("/summary"), api("/log")]);
      setData({ cases, summary, log });
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function reset() {
    try {
      await api("/reset", "POST");
      setSelected(null);
      setTab("all");
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  if (!data) return <p className="p-10 text-center">{error || "Loading…"}</p>;
  const { cases, summary, log } = data;
  const rows = tab === "all" ? cases
    : tab === "demo" ? DEMO_IDS.map((id) => cases.find((c) => c.id === id)).filter(Boolean)
    : cases.filter((c) => c.tab === tab);
  const current = cases.find((c) => c.id === selected);

  return (
    <>
      <nav className="bg-navy text-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4">
          <div>
            <h1 className="text-xl font-bold">Short-Pay Detective</h1>
            <p className="text-xs text-blue-200">Why were you paid short, and what to do about it · Kestrel IT Services (sample data)</p>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => setShowSettings(true)}>Guardrails</Button>
            <Button onClick={reset}>Reset demo</Button>
          </div>
        </div>
      </nav>

      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5">
        {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}

        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Short payments" value={summary.fixed_rule.alerts} sub={`${money(summary.fixed_rule.amount_flagged)} held back`} />
          <Stat label="Worth chasing" value={money(summary.ours.amount_collectable)} sub={`${summary.ours.to_collect_cases} cases`} />
          <Stat label="Need your eyes" value={summary.ours.needs_check} sub="unclear or conflicting" />
          <Stat label="Recovered" value={money(summary.recovered)} sub="simulated" />
        </div>

        <div className="grid gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm md:grid-cols-2">
          <p><b>Fixed rule:</b> “paid less than billed” raises {summary.fixed_rule.alerts} identical alerts.</p>
          <p><b>This tool:</b> AI reads the buyer’s text, rules do the maths, and only {summary.ours.to_collect_cases} cases ask for money. You approve each one.</p>
        </div>

        <div className="overflow-hidden rounded-xl bg-white shadow-sm">
          <div className="flex flex-wrap gap-1 border-b border-slate-200 p-2">
            {TABS.map(([key, label]) => (
              <button key={key} onClick={() => setTab(key)}
                className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${tab === key ? "bg-navy text-white" : "text-slate-600 hover:bg-slate-100"}`}>
                {label} <span className="opacity-70">{key === "all" ? cases.length : key === "demo" ? DEMO_IDS.length : summary.tabs[key]}</span>
              </button>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>{["Buyer", "Fee", "+ GST 18%", "= Bill", "− TDS 2%", "= Should receive", "Received", "To collect", "Next step", "Status"].map((h) => <th key={h} className="whitespace-nowrap px-3 py-2">{h}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} onClick={() => setSelected(c.id)} className="cursor-pointer border-t border-slate-100 hover:bg-blue-50">
                    <td className="px-3 py-3">
                      <button className="text-left font-semibold">{c.buyer.name}</button>
                      <p className="text-xs text-slate-500">{c.id} · {c.invoices.length > 1 ? `${c.invoices.length} bills` : c.invoices[0].number}{c.decision.vip ? " · VIP" : ""}</p>
                    </td>
                    {[c.decision.fee, c.decision.billed - c.decision.fee, c.decision.billed, c.decision.correct_tds,
                      c.decision.billed - c.decision.correct_tds, c.decision.paid].map((n, i) => (
                      <td key={i} className="whitespace-nowrap px-3 py-3 tabular-nums">{money(n)}</td>
                    ))}
                    <td className="px-3 py-3 font-bold">{c.decision.action === "needs_check" ? <span className="font-normal text-amber-700">Not confirmed</span>
                      : c.decision.collectable ? money(c.decision.collectable) : "—"}</td>
                    <td className="px-3 py-3">{c.decision.headline}</td>
                    <td className="px-3 py-3"><Badge c={c} /></td>
                  </tr>
                ))}
                {!rows.length && <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-500">Nothing here yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-xl bg-white p-4 shadow-sm">
            <h2 className="mb-2 font-bold text-navy">Learning log</h2>
            {!log.length && <p className="text-sm text-slate-500">Approve a follow-up and choose an outcome to see what the system learns.</p>}
            <ul className="space-y-2 text-sm">
              {[...log].reverse().slice(0, 6).map((e, i) => (
                <li key={log.length - i}><b>{e.buyer}</b> ({e.case}): {EVENTS[e.event]}
                  {e.learned && <p className="text-teal-700">{e.learned}</p>}</li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl bg-white p-4 shadow-sm">
            <h2 className="mb-2 font-bold text-navy">What we did not build in v1</h2>
            <ul className="list-disc pl-5 text-sm text-slate-600">
              <li>No chatbot</li>
              <li>No sending without your approval</li>
              <li>No automatic changes to your accounting books</li>
              <li>No real payments or Razorpay account connection</li>
            </ul>
          </div>
        </div>
      </main>

      {current && <Drawer key={current.id} c={current} onClose={() => setSelected(null)} onChanged={load} />}
      {showSettings && <Settings onClose={() => setShowSettings(false)} onSaved={load} />}
    </>
  );
}
