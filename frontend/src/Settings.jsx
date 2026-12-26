import { useEffect, useState } from "react";
import { api } from "./api.js";
import { Button } from "./ui.jsx";

const FIELDS = [
  ["vip_threshold", "VIP buyer: yearly billing at least (₹)", 100000],
  ["writeoff_threshold", "Tiny gap: suggest write-off up to (₹)", 50],
  ["min_confidence", "Ask a person when AI confidence is below (0 to 1)", 0.05],
];

export default function Settings({ onClose, onSaved }) {
  const [values, setValues] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => { api("/settings").then(setValues).catch((e) => setError(e.message)); }, []);

  async function save() {
    try {
      await api("/settings", "PUT", Object.fromEntries(FIELDS.map(([k]) => [k, Number(values[k])])));
      await onSaved();
      onClose();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-navy/40 p-4" onClick={onClose}>
      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <h2 className="mb-4 text-lg font-bold text-navy">Guardrails</h2>
        {values && FIELDS.map(([key, label, step]) => (
          <label key={key} className="mb-3 block text-sm">
            {label}
            <input type="number" step={step} min="0" value={values[key]}
              onChange={(e) => setValues({ ...values, [key]: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
          </label>
        ))}
        {error && <p className="mb-2 text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button kind="primary" disabled={!values} onClick={save}>Save</Button>
        </div>
      </div>
    </div>
  );
}
