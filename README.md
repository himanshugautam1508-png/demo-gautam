# SkillSwap — Peer Skill Exchange & Time-Credit Platform

**Roll No:** 2601030103

SkillSwap is a responsive peer-learning marketplace. Students publish skills, book sessions, and exchange time credits instead of money. It opens without sign-in and uses five fictional demo members so both learner and mentor workflows can be demonstrated.

## Required modules

- Skill Marketplace: 14 sample offers, search, category and level filters, sorting, ratings, slot counts, and Fully Booked handling.
- Credit Wallet: each demo member starts with 10 credits; the balance is calculated from the complete ledger.
- Session Booking: one learner per slot, unique booking IDs, immediate debit, and validation for own offers, insufficient credits, taken/past slots, three active bookings, and overlapping sessions.
- My Sessions: booking status, cancellation, refunds, and one rating after completion.
- Mentor Desk: create offers, view bookings in start-time order, and complete sessions only at/after their start time.
- Persistence: PostgreSQL is used on Vercel when DATABASE_URL or POSTGRES_URL is configured; local development uses SQLite.

## Demo usage (no sign-in)

Use the **Demo member** dropdown in the header to switch among Aarav, Priya, Rohan, Meera and Kabir. Each member has an independent 10-credit starting wallet and their own learner/mentor views. The selected member is remembered in the browser session.

Use **Reset demo** to restore the original sample members, offers, bookings, ratings and balances. This resets shared demo data for everyone, so use it only when restarting the assessment demonstration.

## Business rules

All business actions are centralized in `services.py`:

- Booking validates ownership, slot availability and time, active booking limit, overlapping sessions, and wallet balance before recording the booking and debit.
- Cancellation is allowed only while Booked and before the session starts. It refunds the full cost at least two hours before start, otherwise half rounded down; the cancelled slot becomes available again.
- Mentor completion is allowed only at/after session start and awards the mentor once.
- A learner can submit one rating from 1 to 5 after completion; the marketplace average updates.
- Offer creation validates title, category, level, duration, cost and at least one future, non-overlapping slot.
- Wallet balance is always 10 plus the sum of that member's ledger entries.

## Demonstration scenarios

1. **Successful booking:** choose a learner with 10 credits and book a 3-credit slot. Balance becomes 7 and the ledger shows -3.
2. **Own offer blocked:** select the offer's mentor and try to book their own offer.
3. **Slot already taken:** book a slot as one member, switch to another member, and try the same slot.
4. **Insufficient credits:** book two non-overlapping 3-credit sessions as one member (balance 4), then try a 5-credit offer.
5. **Three-booking limit:** make three non-overlapping bookings as one learner and try a fourth.
6. **Overlapping session:** book one slot and try another slot that overlaps it.
7. **Past slot:** attempt a slot whose start time has passed; it is disabled in the picker and rejected by the API.
8. **Full refund:** as the mentor, use **Set +5h (full refund)** on a learner booking; switch to the learner and cancel it.
9. **50% refund:** as the mentor, use **Set +1h (half refund)**; switch to the learner and cancel. A 3-credit session refunds 1 credit.
10. **Mentor earning:** as the mentor, use **Set -1h (completion)**, then click Mark completed. The mentor's wallet and ledger receive the session cost.
11. **Rating once:** switch back to the learner, rate the completed session once, then verify a second rating is blocked.
12. **Refresh persistence:** refresh the page and verify wallet balances, bookings, ratings, offers and ledger entries remain.
13. **Reset:** use Reset demo only after finishing the demonstration to restore clean sample data.

The time-adjustment controls are assessment-demo helpers. They change the selected booked session's start time relative to the real current time; they do not alter the real system clock.

## Run locally

1. Install Python 3.10 or newer.
2. Create and activate a virtual environment.
3. Install dependencies with `pip install -r requirements.txt`.
4. Run `python app.py`.
5. Open http://127.0.0.1:5000.

Local development uses `skillswap.db` (SQLite). On Vercel, configure a managed PostgreSQL integration and set `DATABASE_URL` or `POSTGRES_URL` for durable shared data. The app automatically uses PostgreSQL in the Vercel environment when either variable is present.

## Deployment

The repository is connected to Vercel. The public application is:

https://skillswap-peer-skill-exchange-time.vercel.app

This is an assessment demonstration with fictional sample members, not a production identity or payment system. No sign-in is required; anyone with the public URL can switch demo members and perform demo actions.
