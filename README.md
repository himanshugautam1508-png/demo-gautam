# SkillSwap — Peer Skill Exchange & Time-Credit Platform

**Roll No:** 2601030103

SkillSwap is a responsive peer-learning marketplace. Students publish skills, book one another's sessions, and exchange time credits instead of money.

## Technology

- Python 3 + Flask for the web server and API
- SQLite for persistent members, offers, slots, bookings, ratings and ledger entries
- HTML, CSS and vanilla JavaScript for the frontend
- No build step and no third-party frontend framework

> This Python version uses SQLite for persistence rather than browser `localStorage`. The selected demo member is remembered in browser `localStorage`. SQLite is suitable for this single-instance assessment demo. For a multi-instance production deployment, use a managed PostgreSQL database and persistent secrets/storage configuration.

## Run locally

1. Install Python 3.10 or newer.
2. Extract the project ZIP and open a terminal in the `skillswap_project` folder.
3. Create and activate a virtual environment:

   **macOS/Linux**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

   **Windows**
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   ```

4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
5. Start the app:
   ```bash
   python app.py
   ```
6. Open http://127.0.0.1:5000

The SQLite database `skillswap.db` is created automatically and seeded on first run.

## Deploy on Vercel

This project is configured for Vercel's Python/Flask runtime:

- `app.py` exports the Flask application as `app`.
- `pyproject.toml` sets the Python entrypoint to `app:app`.
- Frontend assets live in `public/` so Vercel can serve them through its CDN.
- On Vercel, the demo SQLite file is placed in `/tmp` because the deployment filesystem is not durable.

Connect the GitHub repository to a Vercel project and deploy the `main` branch. The app can be used as an online demo, but **SQLite data is temporary on Vercel** and may reset when a serverless instance is replaced. Do not use this setup for real student accounts or long-term bookings. For durable multi-user data, migrate the database layer to managed PostgreSQL before production use.

## Optional Render deployment

`render.yaml` is included as an optional Render Blueprint configuration. For Render, use Python, `pip install -r requirements.txt`, and `gunicorn app:app`. Configure a persistent disk and set `SKILLSWAP_DB` to a path on that disk if demo data must survive restarts.

## Other hosting platforms

- **Netlify / GitHub Pages:** Static hosting alone cannot run this Flask backend. They require a backend migration or a separate hosted API.

## Demo members

Aarav, Priya, Rohan, Meera and Kabir. Each begins with 10 credits. Use the member dropdown in the header to test both learner and mentor workflows. All demo data is fictional.

## Business rules

All business actions are centralized in `services.py`:

- `book_slot()` checks ownership, slot availability/time, active booking limit, overlap and wallet balance before writing a booking and debit.
- `cancel_booking()` allows cancellation only while Booked and applies full refund at least 2 hours before start, otherwise half rounded down.
- `complete_booking()` allows mentor completion only at/after session start and awards credits exactly once.
- `rate_booking()` allows one 1–5 rating only after completion.
- `create_offer()` validates required fields and future non-overlapping slots.
- `get_member_balance()` calculates balance as 10 + sum of ledger entries. No separate stored balance is maintained.

## Manual self-test script

Use **Reset Demo** before testing. Switch members from the header to act as learner or mentor. Seeded ratings and the fully booked Physics offer are provided.

1. **Successful booking:** Select Aarav. Book an available 3-credit offer from another member. Wallet should become 7 and show a Booking entry of -3.
2. **Insufficient credits:** Spend credits until a member has 4, then attempt a 5-credit session. It must be blocked with an insufficient-credit message.
3. **Own offer:** Select Aarav and try to book Aarav's Python or Java offer. It must be blocked.
4. **Taken slot:** Book a slot as one member, switch to another member and try the same slot. It must be blocked.
5. **Three active bookings:** Book three non-overlapping future sessions as one learner, then try a fourth. It must be blocked.
6. **Overlap:** Book one slot, then try another session whose time overlaps. The second booking must be blocked.
7. **Full refund:** Book a session, switch to its mentor, use the DEMO control to set the session 5 hours ahead, switch back to the learner and cancel. Expected refund is the full cost.
8. **Half refund:** Book a session, use the DEMO control to set it 1 hour ahead, then cancel as learner. A 3-credit session refunds 1 credit (floor of 1.5).
9. **Completed cancellation:** Complete a session as mentor, then try to cancel it as learner. It must be rejected.
10. **Completion before start:** On the mentor desk, try Mark completed while the session is in the future. It must be blocked. Use the DEMO control **Set 1h ago**, then complete it. Mentor wallet and ledger should increase by the session cost.
11. **Cancelled completion:** Cancel a booking as learner, then try to complete it as mentor. It must be rejected.
12. **Rating once:** After completion, switch to learner and submit a 1–5 rating. A second rating is not offered and the service rejects duplicates. Marketplace average/count should update.
13. **Offer without slots:** In Mentor Desk, remove all slots (or submit without a valid slot). It must be rejected.
14. **Refresh persistence:** Create an offer, book/cancel/complete a session, add a rating, refresh. Data should remain in the SQLite database.
15. **Ledger invariant:** Switch through all five members. Every wallet must equal `10 + sum(the member's ledger amounts)`. The Wallet page displays the reconciliation equation.

## Known limitations

- This assessment demo has no authentication; anyone with the public URL can switch demo members and perform actions.
- SQLite is intended for a single app instance. Use PostgreSQL for horizontally scaled production deployment.
- Vercel uses temporary `/tmp` SQLite storage for this demo. Configure managed PostgreSQL before relying on long-term hosted data.
- Demo time controls deliberately alter stored slot times. Use Reset Demo to restore the original relative schedule.
- Sample members, offers and ratings are fictional.