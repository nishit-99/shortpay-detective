"""Ask Gemini to read all 28 cases once (cached), then score the result. Safe to re-run."""
import time
from app import ai
from app.main import SEED, summary

failed = 0
for c in SEED["cases"]:
    ok, info = ai.read_with_gemini(c)
    print(c["id"], info)
    if not ok:
        failed += 1
        if failed >= 3:
            print("Stopping: 3 failures. Check the key, model name or daily limit.")
            break
    if info.startswith("Read by"):
        time.sleep(5)  # stay under the per-minute limit

n = sum(ai.current_reading(c)["source"] == "gemini" for c in SEED["cases"])
s = summary()["answer_key"]
print(f"\n{n} of {s['total']} cases use a real Gemini reading.")
print(f"Suggested action matches our answer key in {s['matched']} of {s['total']}.")
for c in SEED["cases"]:
    from app.main import view
    got, want = view(c)["decision"]["action"], c["truth"]["action"]
    if got != want and not (got == "vip_hold" and want == "collect"):
        print(f"  {c['id']}: got {got}, expected {want}")
