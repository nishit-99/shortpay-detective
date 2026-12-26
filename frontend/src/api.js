export async function api(path, method = "GET", body) {
  let r;
  try {
    r = await fetch("/api" + path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Cannot reach the app. Is the screen server still running?");
  }
  if (!r.ok) {
    const data = await r.json().catch(() => null);
    if (!data) throw new Error("The backend is not responding. Start uvicorn, then refresh.");
    throw new Error(typeof data.detail === "string" ? data.detail : "Please check the values entered.");
  }
  // Show rupees with Indian commas (₹1,77,000) everywhere, including backend sentences.
  const text = await r.text();
  return JSON.parse(text.replace(/₹(\d{1,3}(?:,\d{3})+)/g, (_, n) => money(Number(n.replaceAll(",", "")))));
}

export const money = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
