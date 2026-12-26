# Short-Pay Detective

Why was a bill paid short, and what should the merchant do about it?
Razorpay x BITS Pilani AI APM assignment, Track 01. **All data is synthetic.** Nothing is really sent or paid.

- AI (Gemini) reads the buyer's message and bank note.
- Plain rules do the maths and pick an action.
- A person approves every action.

Start with the **Demo cases** tab. See [BUILD_LOG.md](BUILD_LOG.md) for how AI was used.

## Run locally
    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app
Open http://127.0.0.1:8000. A Gemini key in `backend/.env` is optional.

The answer key in `data/seed.json` was written alongside the rules, so matching it shows
consistency, not real-world accuracy.
