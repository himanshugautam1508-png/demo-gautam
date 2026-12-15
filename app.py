from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sqlite3
from contextlib import closing

IS_POSTGRES = bool(os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")) and bool(os.environ.get("VERCEL"))
if IS_POSTGRES:
    import psycopg
    from psycopg.rows import dict_row
    from db_compat import PostgresConnection

from flask import Flask, jsonify, render_template, request

from services import (
    init_db, seed_demo_data, get_state, book_slot, cancel_booking,
    complete_booking, rate_booking, create_offer, shift_booking_time,
    reset_demo, get_member_balance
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
    member_id = request.args.get("member_id", "m1")
    with closing(db()) as conn:
        return jsonify(get_state(conn, member_id))


@app.post("/api/book")
def api_book():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = book_slot(conn, data.get("member_id"), data.get("slot_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/cancel")
def api_cancel():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = cancel_booking(conn, data.get("member_id"), data.get("booking_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/complete")
def api_complete():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = complete_booking(conn, data.get("member_id"), data.get("booking_id"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/rate")
def api_rate():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = rate_booking(conn, data.get("member_id"), data.get("booking_id"), data.get("rating"))
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/offers")
def api_create_offer():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = create_offer(conn, data.get("member_id"), data)
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/demo/shift")
def api_demo_shift():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = shift_booking_time(
            conn, data.get("member_id"), data.get("booking_id"),
            data.get("hours_from_now")
        )
        return jsonify(result), (200 if result["ok"] else 400)


@app.post("/api/reset")
def api_reset():
    with closing(db()) as conn:
        result = reset_demo(conn)
        return jsonify(result), (200 if result["ok"] else 400)


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "app": "SkillSwap"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)