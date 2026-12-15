from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sqlite3
from contextlib import closing

import secrets

IS_POSTGRES = bool(os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")) and bool(os.environ.get("VERCEL"))
if IS_POSTGRES:
    import psycopg
    from psycopg.rows import dict_row
    from db_compat import PostgresConnection

from flask import Flask, g, jsonify, make_response, redirect, render_template, request, session

from services import (
    init_db, seed_demo_data, get_state, book_slot, cancel_booking,
    complete_booking, rate_booking, create_offer, shift_booking_time,
    reset_demo, get_member_balance, ensure_member
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.environ.get(
    "SKILLSWAP_DB",
    "/tmp/skillswap.db" if os.environ.get("VERCEL") else str(BASE_DIR / "skillswap.db"),
)

# Vercel serves files from /public through its CDN. Using the same folder as
# Flask static assets keeps local development working too.
app = Flask(__name__, static_folder="public", static_url_path="")
app.config["JSON_SORT_KEYS"] = False

app.secret_key = os.environ.get("SECRET_KEY", "local-development-only-change-me")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=14),
)

@app.before_request
def canonicalize_vercel_host():
    canonical_host = "skillswap-peer-skill-exchange-time.vercel.app"
    current_host = request.host.split(":")[0].lower()
    if os.environ.get("VERCEL") and current_host.endswith(".vercel.app") and current_host != canonical_host:
        path = request.full_path if request.query_string else request.path
        return redirect(f"https://{canonical_host}{path}", code=308)


@app.before_request
def assign_guest_member():
    """Give each browser a persistent anonymous SkillSwap profile."""
    if request.path.startswith("/api/") and request.path != "/api/health":
        guest_id = session.get("guest_id")
        if not guest_id:
            guest_id = "guest-" + secrets.token_hex(12)
            session["guest_id"] = guest_id
            session.permanent = True
        g.member_id = guest_id
        with closing(db()) as conn:
            ensure_member(conn, guest_id, f"Guest {guest_id[-4:]}")



def db():
    if IS_POSTGRES:
        raw = psycopg.connect(
            os.environ.get("DATABASE_URL") or os.environ["POSTGRES_URL"],
            connect_timeout=10,
            row_factory=dict_row,
        )
        return PostgresConnection(raw)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


with closing(db()) as conn:
    init_db(conn, postgres=IS_POSTGRES)
    seed_demo_data(conn)


@app.get("/")
def index():
    return render_template("index.html", roll_number="2601030103")


@app.get("/api/state")
def api_state():
    member_id = g.member_id
    with closing(db()) as conn:
        return jsonify(get_state(conn, member_id))


@app.post("/api/book")
def api_book():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = book_slot(conn, g.member_id, data.get("slot_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/cancel")
def api_cancel():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = cancel_booking(conn, str(g.auth_user["id"]), data.get("booking_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/complete")
def api_complete():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = complete_booking(conn, str(g.auth_user["id"]), data.get("booking_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/rate")
def api_rate():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = rate_booking(conn, str(g.auth_user["id"]), data.get("booking_id"), data.get("rating"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/offers")
def api_create_offer():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = create_offer(conn, str(g.auth_user["id"]), data)
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/demo/shift")
def api_demo_shift():
    return jsonify({"ok": False, "message": "Demo time controls are disabled for signed-in accounts."}), 403


@app.post("/api/reset")
def api_reset():
    return jsonify({"ok": False, "message": "Demo reset is disabled on the live app."}), 403


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "app": "SkillSwap"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)