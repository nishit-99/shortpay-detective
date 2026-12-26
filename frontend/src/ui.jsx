const BADGES = {
  collect: ["Ask for money", "bg-blue-100 text-blue-800"],
  get_proof: ["Get certificate", "bg-emerald-100 text-emerald-800"],
  fix_next_time: ["Correct future TDS", "bg-teal-100 text-teal-800"],
  needs_check: ["Needs check", "bg-amber-100 text-amber-800"],
  vip_hold: ["VIP review", "bg-purple-100 text-purple-800"],
  write_off: ["Write off", "bg-slate-200 text-slate-700"],
  sent: ["Sent, waiting", "bg-indigo-100 text-indigo-800"],
  resolved: ["Resolved", "bg-green-600 text-white"],
  held: ["On hold", "bg-purple-100 text-purple-800"],
};

export function badgeKey(c) {
  if (c.tab === "sent" || c.tab === "resolved") return c.tab;
  if (c.tab === "vip_hold" && c.decision.action !== "vip_hold") return "held";
  return c.decision.action;
}

export function Badge({ c }) {
  const [label, style] = BADGES[badgeKey(c)];
  return <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${style}`}>{label}</span>;
}

export function Button({ kind = "ghost", ...props }) {
  const styles = {
    primary: "bg-brand text-white hover:bg-blue-600",
    ghost: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
  };
  return <button {...props} className={`rounded-lg px-3 py-2 text-sm font-semibold ${styles[kind]} ${props.className || ""}`} />;
}
