# SkillSwap — Submission Note

**Roll No:** 2601030103

## Completed features

- Public responsive application; opens without sign-in.
- Five fictional demo members with a header dropdown to switch learner/mentor identity; each starts with 10 credits.
- Marketplace with 14 offers, search, category/level filters, combined sorting, ratings, open-slot counts and Fully Booked handling.
- Booking validation for insufficient credits, own offer, past/taken slot, three-active-booking limit and overlapping sessions.
- Booking confirmation with unique ID and immediate ledger debit.
- Ledger-derived wallet balance, refunds, mentor earnings and reconciliation.
- Full refund at least two hours before a session; 50% refund inside two hours, rounded down; cancelled slots reopen.
- Mentor completion only at/after session start, with one-time credit earning.
- One 1–5 rating per completed booking; offer average updates.
- Offer creation validation, bookings sorted by start time, and persistence across refresh.
- Demo time-adjustment controls for full-refund, half-refund and completion demonstrations.
- Reset Demo control restores original sample data.
- Roll number 2601030103 displayed on the landing page/header and footer.
- CSV ledger export.

## AI tools used

- ChatGPT (OpenAI): project planning, code generation, validation logic review and documentation drafting.

## Demo notes

Use the **Demo member** dropdown to switch between Aarav, Priya, Rohan, Meera and Kabir. For the refund and completion scenarios, open Mentor Desk and use the time-adjustment buttons on a booked session, then switch to the learner to cancel or back to the mentor to complete it. Use Reset demo only when you want to restore all shared sample data.

## Known limitation

This is an assessment demo using fictional shared demo identities, not a production authentication system. Anyone with the public URL can switch members and perform demo actions. Reset demo resets shared data for all visitors.
