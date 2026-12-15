# SkillSwap — Peer Skill Exchange Platform

A Flask + SQLite web app for students to teach skills, book peer-learning sessions, and exchange time credits.

## Features
- Skill marketplace with search, category/level filters, and sorting
- Four fictional demo members; each starts with 10 credits
- Credit wallet and transaction ledger
- Session booking with checks for own-offer booking, insufficient credits, taken/past slots, three-booking limit, and overlapping sessions
- Cancellation with full refund at least 2 hours before start; otherwise 50% rounded down
- Mentor desk to create offers and complete sessions after their start time
- One rating per completed session
- SQLite persistence

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Deploy on Render
1. Push this repository to GitHub.
2. In Render, choose **New + → Blueprint** and select this repository.
3. Render reads `render.yaml`, installs requirements and starts Gunicorn.
4. The persistent disk stores the SQLite database across deploys.

## Before submission
- Replace `REPLACE_WITH_YOUR_ROLL_NUMBER` in `templates/index.html` with your actual college roll number.
- Test all booking, cancellation, completion and rating rules.
- The demo has no authentication by design, as requested in the assignment. It uses fictional sample members.

## Notes
This is an educational demo. For a production multi-user service, add authentication, CSRF protection, stronger input validation, database migrations and transactional concurrency tests.
