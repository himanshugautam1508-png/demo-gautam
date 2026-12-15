from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sqlite3
from contextlib import closing
from http.cookies import SimpleCookie

import requests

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
NEON_AUTH_BASE_URL = os.environ.get("NEON_AUTH_BASE_URL", "").rstrip("/")


def _auth_headers():
    origin = os.environ.get("APP_ORIGIN", request.host_url.rstrip("/")).rstrip("/")
    return {"Origin": origin, "Referer": f"{origin}/"}

def _friendly_auth_error(payload):
    if isinstance(payload, dict):
        raw = str(payload.get("message") or payload.get("error") or "")
        if "invalid origin" in raw.lower() or "invalid_origin" in raw.lower():
            return "This website domain is not yet approved in Neon Auth. Add https://skillswap-peer-skill-exchange-time.vercel.app under Neon Console → Auth → Configuration → Domains, then try again."
        return raw or "Could not complete authentication. Please try again."
    return "Could not complete authentication. Please try again."


def _extract_auth_cookie(response):
    for name, value in response.cookies.items():
        if "session_token" in name:
            return name, value
    parsed = SimpleCookie()
    try:
        parsed.load(response.headers.get("Set-Cookie", ""))
    except Exception:
        pass
    for name, morsel in parsed.items():
        if "session_token" in name:
            return name, morsel.value
    try:
        data = response.json()
    except Exception:
        data = {}
    if isinstance(data, dict):
        token = data.get("token") or (data.get("session") or {}).get("token")
        if token:
            return "better-auth.session_token", token
    return None, None


def _neon_session(token=None, cookie_name=None):
    token = token or request.cookies.get("skillswap_auth")
    cookie_name = cookie_name or session.get("auth_cookie_name", "better-auth.session_token")
    if not token or not NEON_AUTH_BASE_URL:
        return None
    try:
        response = requests.get(
            f"{NEON_AUTH_BASE_URL}/get-session",
            headers={"Cookie": f"{cookie_name}={token}", **_auth_headers()},
            timeout=8,
        )
        if not response.ok:
            return None
        payload = response.json()
        if not isinstance(payload, dict) or not payload.get("user"):
            return None
        return payload["user"]
    except (requests.RequestException, ValueError):
        return None


def _complete_auth(response):
    cookie_name, token = _extract_auth_cookie(response)
    if not token:
        try:
            payload = response.json()
        except Exception:
            payload = {}
        message = "Account created. Please sign in to continue."
        if isinstance(payload, dict):
            message = payload.get("message") or message
        return jsonify({"ok": True, "needs_signin": True, "message": message}), 200
    user = _neon_session(token, cookie_name)
    if not user or not user.get("id"):
        return jsonify({"ok": False, "message": "Authentication succeeded, but the session could not be verified. Please try signing in again."}), 401
    session.clear()
    session["auth_cookie_name"] = cookie_name
    session.permanent = True
    with closing(db()) as conn:
        ensure_member(conn, str(user["id"]), user.get("name") or user.get("email") or "SkillSwap member", user.get("email"))
    result = make_response(jsonify({"ok": True, "message": "Signed in successfully.", "user": {"id": str(user["id"]), "name": user.get("name"), "email": user.get("email")}}))
    result.set_cookie("skillswap_auth", token, httponly=True, secure=bool(os.environ.get("VERCEL")), samesite="Lax", max_age=60*60*24*14, path="/")
    return result


@app.post("/auth/signup")
def auth_signup():
    if not NEON_AUTH_BASE_URL:
        return jsonify({"ok": False, "message": "Authentication is not configured yet."}), 503
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not name or len(name) > 80 or "@" not in email or len(password) < 8:
        return jsonify({"ok": False, "message": "Enter your name, a valid email, and a password of at least 8 characters."}), 400
    try:
        upstream = requests.post(f"{NEON_AUTH_BASE_URL}/sign-up/email", json={"name": name, "email": email, "password": password}, headers=_auth_headers(), timeout=12)
    except requests.RequestException:
        return jsonify({"ok": False, "message": "Could not reach the authentication service. Please try again."}), 502
    if not upstream.ok:
        try:
            payload = upstream.json()
            message = _friendly_auth_error(payload)
        except Exception:
            message = "Could not create account. Please try again."
        return jsonify({"ok": False, "message": message}), upstream.status_code
    return _complete_auth(upstream)


@app.post("/auth/login")
def auth_login():
    if not NEON_AUTH_BASE_URL:
        return jsonify({"ok": False, "message": "Authentication is not configured yet."}), 503
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not email or not password:
        return jsonify({"ok": False, "message": "Enter your email and password."}), 400
    try:
        upstream = requests.post(f"{NEON_AUTH_BASE_URL}/sign-in/email", json={"email": email, "password": password}, headers=_auth_headers(), timeout=12)
    except requests.RequestException:
        return jsonify({"ok": False, "message": "Could not reach the authentication service. Please try again."}), 502
    if not upstream.ok:
        try:
            payload = upstream.json()
            message = _friendly_auth_error(payload) or "Email or password is incorrect."
        except Exception:
            message = "Email or password is incorrect."
        return jsonify({"ok": False, "message": message}), upstream.status_code
    return _complete_auth(upstream)


@app.get("/auth/session")
def auth_session():
    user = _neon_session()
    if not user:
        return jsonify({"ok": False}), 401
    with closing(db()) as conn:
        ensure_member(conn, str(user["id"]), user.get("name") or user.get("email") or "SkillSwap member", user.get("email"))
    return jsonify({"ok": True, "user": {"id": str(user["id"]), "name": user.get("name"), "email": user.get("email")}})


@app.post("/auth/logout")
def auth_logout():
    token = request.cookies.get("skillswap_auth")
    cookie_name = session.get("auth_cookie_name", "better-auth.session_token")
    if token and NEON_AUTH_BASE_URL:
        try:
            requests.post(f"{NEON_AUTH_BASE_URL}/sign-out", headers={"Cookie": f"{cookie_name}={token}", **_auth_headers()}, timeout=5)
        except requests.RequestException:
            pass
    session.clear()
    response = make_response(jsonify({"ok": True}))
    response.delete_cookie("skillswap_auth", path="/")
    return response


@app.before_request
def canonicalize_vercel_host():
    canonical_host = "skillswap-peer-skill-exchange-time.vercel.app"
    current_host = request.host.split(":")[0].lower()
    if os.environ.get("VERCEL") and current_host.endswith(".vercel.app") and current_host != canonical_host:
        path = request.full_path if request.query_string else request.path
        return redirect(f"https://{canonical_host}{path}", code=308)


@app.before_request
def require_authenticated_api():
    if request.path.startswith("/api/") and request.path != "/api/health":
        user = _neon_session()
        if not user or not user.get("id"):
            return jsonify({"ok": False, "message": "Please sign in to continue."}), 401
        g.auth_user = user
        with closing(db()) as conn:
            ensure_member(conn, str(user["id"]), user.get("name") or user.get("email") or "SkillSwap member", user.get("email"))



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
    member_id = str(g.auth_user["id"])
    with closing(db()) as conn:
        return jsonify(get_state(conn, member_id))


@app.post("/api/book")
def api_book():
    data = request.get_json(silent=True) or {}
    with closing(db()) as conn:
        result = book_slot(conn, str(g.auth_user["id"]), data.get("slot_id"))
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