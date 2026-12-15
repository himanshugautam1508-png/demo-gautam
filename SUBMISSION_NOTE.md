# SkillSwap — Submission Note

**Roll No:** 2601030103

## Completed features

- Responsive SkillSwap interface with Marketplace, Wallet, My Sessions and Mentor Desk.
- Five fictional demo members with member switching and 10 starting credits each.
- Marketplace search, category/level filters, combined sorting, ratings, open-slot counts and Fully Booked handling.
- Centralized booking validation: insufficient credits, own offer, past/taken slot, three-active-booking limit and overlapping sessions.
- Ledger-derived wallet balance with booking debits, cancellation refunds, mentor earnings and reconciliation display.
- Cancellation rules: full refund at least two hours before start; 50% rounded down inside two hours.
- Mentor completion only at/after session start, with one-time earning.
- One 1–5 learner rating per completed booking.
- Offer creation with field, duration, cost, future-slot and overlap validation.
- SQLite persistence, Reset Demo, CSV ledger export and demo time controls.
- Roll number displayed in the header on every view.

## AI tools used

- ChatGPT (OpenAI): project planning, code generation, validation logic review and documentation drafting.

## Known issues / limitations

- No authentication; the member dropdown is for assessment demonstration only.
- Hosted SQLite needs persistent disk configuration. Free/ephemeral hosting may reset database files.
- For production multi-instance deployment, migrate SQLite to PostgreSQL.
- Demo time controls modify stored slot times by design. Reset Demo restores the seed data.

## Deployment

Recommended host: Vercel (Flask/Python runtime). The project is configured for Vercel; SQLite data in `/tmp` is temporary and may reset between serverless instances. Follow `README.md` and verify the live URL.