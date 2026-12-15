"""All SkillSwap business rules live in this module."""
from datetime import datetime, timedelta, timezone
import json
import math
import random
import sqlite3
import time

STARTING_CREDITS = 10
MEMBERS = [
    ("m1", "Aarav", "Python, Programming"),
    ("m2", "Priya", "Design, Languages"),
    ("m3", "Rohan", "Music, Business"),
    ("m4", "Meera", "Academics, Languages"),
    ("m5", "Kabir", "Web Development, Design"),
]

def now_utc():
    return datetime.now(timezone.utc)

def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")

def parse_dt(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None

def result(ok, message, **extra):
    return {"ok": ok, "message": message, **extra}

def init_db(conn, postgres=False):
    schema = """
    CREATE TABLE IF NOT EXISTS members (
      id TEXT PRIMARY KEY, name TEXT NOT NULL, bio TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS offers (
      id TEXT PRIMARY KEY, mentor_id TEXT NOT NULL REFERENCES members(id),
      title TEXT NOT NULL, category TEXT NOT NULL, level TEXT NOT NULL,
      duration INTEGER NOT NULL, cost INTEGER NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS slots (
      id TEXT PRIMARY KEY, offer_id TEXT NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
      start_at TEXT NOT NULL, end_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bookings (
      id TEXT PRIMARY KEY, slot_id TEXT NOT NULL REFERENCES slots(id),
      offer_id TEXT NOT NULL REFERENCES offers(id), learner_id TEXT NOT NULL REFERENCES members(id),
      mentor_id TEXT NOT NULL REFERENCES members(id), cost INTEGER NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('Booked','Completed','Cancelled')),
      created_at TEXT NOT NULL, completed_at TEXT
    );
    CREATE TABLE IF NOT EXISTS ledger (
      id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT NOT NULL REFERENCES members(id),
      type TEXT NOT NULL CHECK(type IN ('Booking','Refund','Earning')),
      amount INTEGER NOT NULL, booking_id TEXT, description TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS ratings (
      id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id TEXT NOT NULL UNIQUE REFERENCES bookings(id),
      offer_id TEXT NOT NULL REFERENCES offers(id), learner_id TEXT NOT NULL REFERENCES members(id),
      score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5), created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_slots_offer ON slots(offer_id);
    CREATE INDEX IF NOT EXISTS idx_bookings_learner ON bookings(learner_id, status);
    CREATE INDEX IF NOT EXISTS idx_bookings_mentor ON bookings(mentor_id, status);
    CREATE UNIQUE INDEX IF NOT EXISTS idx_active_booking_per_slot
      ON bookings(slot_id) WHERE status != 'Cancelled';
    CREATE UNIQUE INDEX IF NOT EXISTS idx_booking_debit_once
      ON ledger(member_id, booking_id) WHERE type = 'Booking';
    CREATE UNIQUE INDEX IF NOT EXISTS idx_booking_refund_once
      ON ledger(member_id, booking_id) WHERE type = 'Refund';
    CREATE UNIQUE INDEX IF NOT EXISTS idx_booking_earning_once
      ON ledger(member_id, booking_id) WHERE type = 'Earning';
    """
    if postgres:
        schema = schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    conn.executescript(schema)
    conn.commit()

def _clear_all(conn):
    conn.execute("DELETE FROM ratings")
    conn.execute("DELETE FROM ledger")
    conn.execute("DELETE FROM bookings")
    conn.execute("DELETE FROM slots")
    conn.execute("DELETE FROM offers")
    conn.execute("DELETE FROM members")
    conn.commit()

def seed_demo_data(conn):
    if conn.execute("SELECT COUNT(*) AS member_count FROM members").fetchone()["member_count"]:
        return
    _seed(conn)

def _seed(conn):
    for row in MEMBERS:
        conn.execute("INSERT INTO members(id,name,bio) VALUES(?,?,?)", row)

    offers = [
      ("o1","m1","Python Problem Solving","Programming","Beginner",60,3),
      ("o2","m1","Java Fundamentals","Programming","Intermediate",60,4),
      ("o3","m1","Excel for Students","Business","Beginner",30,2),
      ("o4","m2","UI Design Basics","Design","Beginner",60,3),
      ("o5","m2","Figma Prototyping","Design","Intermediate",30,2),
      ("o6","m2","Spoken French","Languages","Beginner",60,4),
      ("o7","m3","Guitar for Beginners","Music","Beginner",30,2),
      ("o8","m3","Business Pitching","Business","Advanced",60,5),
      ("o9","m3","Music Theory","Music","Intermediate",60,3),
      ("o10","m4","Calculus Made Simple","Academics","Intermediate",60,4),
      ("o11","m4","English Conversation","Languages","Beginner",30,1),
      ("o12","m4","Physics Problem Solving","Academics","Advanced",60,5),
      ("o13","m5","HTML & CSS Starter","Programming","Beginner",60,3),
      ("o14","m5","Portfolio Review","Design","Advanced",30,2),
    ]
    current = now_utc()
    for oid, mentor, title, category, level, duration, cost in offers:
        conn.execute(
          "INSERT INTO offers VALUES(?,?,?,?,?,?,?,?)",
          (oid,mentor,title,category,level,duration,cost,iso(current))
        )
        # Deterministic relative slots: a close slot, a ~3h slot, and later slots.
        offsets = ([0.75, 3, 26, 50] if oid == "o12" else
                   [28, 52, 76, 124] if oid == "o14" else
                   [0.75, 3, 26, 74, 122, 150])
        for idx, hours in enumerate(offsets):
            start = current + timedelta(hours=hours, minutes=(idx * 15))
            end = start + timedelta(minutes=duration)
            sid = f"{oid}-s{idx+1}"
            conn.execute("INSERT INTO slots VALUES(?,?,?,?)", (sid,oid,iso(start),iso(end)))

    # Make one offer fully booked using completed seed bookings. They occupy every slot.
    for idx in range(4):
        slot_id = f"o12-s{idx+1}"
        booking_id = f"BK-SEED-{idx+1}"
        conn.execute(
          """INSERT INTO bookings(id,slot_id,offer_id,learner_id,mentor_id,cost,status,created_at,completed_at)
             VALUES(?,?,?,?,?,?,?,?,?)""",
          (booking_id,slot_id,"o12","m1","m4",5,"Completed",iso(current),iso(current))
        )
    # Seed ratings so marketplace averages are populated.
    seed_ratings = [
      ("BK-SEED-R1","o1","m2",5), ("BK-SEED-R2","o1","m3",4),
      ("BK-SEED-R3","o4","m1",5), ("BK-SEED-R4","o4","m5",4),
      ("BK-SEED-R5","o7","m4",5), ("BK-SEED-R6","o10","m2",4),
      ("BK-SEED-R7","o13","m3",5),
    ]
    # Ratings refer to existing bookings, so create harmless completed seed records.
    for i, (bid, oid, learner, score) in enumerate(seed_ratings):
        slot_id = f"{oid}-s{(i % 3)+1}"
        # Avoid reusing the fully-booked offer slots.
        conn.execute(
          """INSERT INTO bookings(id,slot_id,offer_id,learner_id,mentor_id,cost,status,created_at,completed_at)
             VALUES(?,?,?,?,?,?,?,?,?)""",
          (bid,slot_id,oid,learner,
           conn.execute("SELECT mentor_id FROM offers WHERE id=?",(oid,)).fetchone()["mentor_id"],
           conn.execute("SELECT cost FROM offers WHERE id=?",(oid,)).fetchone()["cost"],
           "Completed",iso(current),iso(current))
        )
        conn.execute("INSERT INTO ratings(booking_id,offer_id,learner_id,score,created_at) VALUES(?,?,?,?,?)",
                     (bid,oid,learner,score,iso(current)))
    conn.commit()

def ensure_member(conn, member_id, name, email=None):
    """Create a SkillSwap profile for a verified Neon Auth user."""
    safe_name = (str(name or "").strip()[:80] or "SkillSwap member")
    bio = "Verified SkillSwap member"
    conn.execute(
      "INSERT INTO members(id,name,bio) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING",
      (str(member_id), safe_name, bio)
    )
    conn.commit()


def get_member_balance(conn, member_id):
    row = conn.execute("SELECT COALESCE(SUM(amount),0) AS total FROM ledger WHERE member_id=?",(member_id,)).fetchone()
    return STARTING_CREDITS + int(row["total"])

def _slot_status(conn, slot):
    booking = conn.execute(
      "SELECT status FROM bookings WHERE slot_id=? AND status!='Cancelled' LIMIT 1",(slot["id"],)
    ).fetchone()
    if booking:
        return "taken"
    start = parse_dt(slot["start_at"])
    return "past" if start and start <= now_utc() else "available"

def get_state(conn, member_id):
    member = conn.execute("SELECT * FROM members WHERE id=?",(member_id,)).fetchone()
    if not member:
        member = conn.execute("SELECT * FROM members WHERE id='m1'").fetchone()
        member_id = "m1"
    members = [dict(x) for x in conn.execute("SELECT id,name,bio FROM members WHERE id IN ('m1','m2','m3','m4','m5') ORDER BY name")]
    offers = []
    for row in conn.execute("""
      SELECT o.*, m.name AS mentor_name,
       (SELECT AVG(score) FROM ratings r WHERE r.offer_id=o.id) AS avg_rating,
       (SELECT COUNT(*) FROM ratings r WHERE r.offer_id=o.id) AS rating_count
      FROM offers o JOIN members m ON m.id=o.mentor_id ORDER BY o.title
    """):
        offer = dict(row)
        if offer.get("avg_rating") is not None:
            offer["avg_rating"] = round(float(offer["avg_rating"]), 2)
        slots = [dict(s) for s in conn.execute("SELECT * FROM slots WHERE offer_id=? ORDER BY start_at",(offer["id"],))]
        for slot in slots:
            slot["status"] = _slot_status(conn, slot)
        offer["slots"] = slots
        offer["open_slots"] = sum(1 for s in slots if s["status"] == "available")
        offers.append(offer)

    ledger = []
    running = STARTING_CREDITS
    rows = conn.execute("""
      SELECT l.*, b.offer_id, o.title AS skill
      FROM ledger l LEFT JOIN bookings b ON b.id=l.booking_id
      LEFT JOIN offers o ON o.id=b.offer_id
      WHERE l.member_id=? ORDER BY l.id ASC
    """,(member_id,)).fetchall()
    for row in rows:
        item = dict(row)
        running += item["amount"]
        item["running_balance"] = running
        ledger.append(item)
    ledger.reverse()

    my_sessions = conn.execute("""
      SELECT b.*, o.title AS skill, o.category, o.duration,
             m.name AS mentor_name, s.start_at, s.end_at,
             (SELECT score FROM ratings r WHERE r.booking_id=b.id) AS my_rating
      FROM bookings b JOIN offers o ON o.id=b.offer_id
      JOIN members m ON m.id=b.mentor_id JOIN slots s ON s.id=b.slot_id
      WHERE b.learner_id=? ORDER BY s.start_at DESC
    """,(member_id,)).fetchall()

    mentor_sessions = conn.execute("""
      SELECT b.*, o.title AS skill, s.start_at, s.end_at, m.name AS learner_name
      FROM bookings b JOIN offers o ON o.id=b.offer_id
      JOIN slots s ON s.id=b.slot_id JOIN members m ON m.id=b.learner_id
      WHERE b.mentor_id=? ORDER BY s.start_at ASC
    """,(member_id,)).fetchall()

    return {
      "members": members, "current_member": dict(member),
      "balance": get_member_balance(conn,member_id), "starting_credits": STARTING_CREDITS,
      "ledger_sum": get_member_balance(conn,member_id)-STARTING_CREDITS,
      "ledger": ledger, "offers": offers,
      "my_sessions": [dict(x) for x in my_sessions],
      "mentor_sessions": [dict(x) for x in mentor_sessions],
      "server_now": iso(now_utc())
    }

def _active_bookings(conn, learner_id):
    return conn.execute(
      "SELECT b.*, s.start_at, s.end_at FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.learner_id=? AND b.status='Booked'",
      (learner_id,)
    ).fetchall()

def book_slot(conn, learner_id, slot_id):
    if not learner_id or not slot_id:
        return result(False,"Choose a member and a time slot.")
    try:
        conn.execute("BEGIN IMMEDIATE")
        offer = conn.execute("""
          SELECT o.*, s.id AS slot_id, s.start_at, s.end_at
          FROM slots s JOIN offers o ON o.id=s.offer_id WHERE s.id=?
        """,(slot_id,)).fetchone()
        if not offer:
            conn.rollback(); return result(False,"That time slot does not exist.")
        if learner_id == offer["mentor_id"]:
            conn.rollback(); return result(False,"You cannot book your own offer.")
        start = parse_dt(offer["start_at"])
        if not start or start <= now_utc():
            conn.rollback(); return result(False,"This slot is in the past and cannot be booked.")
        occupied = conn.execute(
          "SELECT id FROM bookings WHERE slot_id=? AND status!='Cancelled'",(slot_id,)
        ).fetchone()
        if occupied:
            conn.rollback(); return result(False,"This slot has already been taken.")
        active = _active_bookings(conn, learner_id)
        if len(active) >= 3:
            conn.rollback(); return result(False,"Booking limit reached: you can have at most 3 active sessions.")
        new_start, new_end = parse_dt(offer["start_at"]), parse_dt(offer["end_at"])
        for booking in active:
            a, b = parse_dt(booking["start_at"]), parse_dt(booking["end_at"])
            if a and b and new_start < b and a < new_end:
                conn.rollback(); return result(False,"This session overlaps another one of your booked sessions.")
        balance = get_member_balance(conn, learner_id)
        if balance < offer["cost"]:
            conn.rollback(); return result(False,f"Not enough credits. This session costs {offer['cost']}; your balance is {balance}.")
        booking_id = f"BK-{int(time.time()*1000)}-{random.randint(100,999)}"
        created = iso(now_utc())
        conn.execute(
          """INSERT INTO bookings(id,slot_id,offer_id,learner_id,mentor_id,cost,status,created_at)
             VALUES(?,?,?,?,?,?,?,?)""",
          (booking_id,slot_id,offer["id"],learner_id,offer["mentor_id"],offer["cost"],"Booked",created)
        )
        conn.execute(
          "INSERT INTO ledger(member_id,type,amount,booking_id,description,created_at) VALUES(?,?,?,?,?,?)",
          (learner_id,"Booking",-offer["cost"],booking_id,f"Booked {offer['title']}",created)
        )
        conn.commit()
        return result(True,f"Booking confirmed! ID: {booking_id}. New balance: {get_member_balance(conn,learner_id)} credits.",
                      booking_id=booking_id,balance=get_member_balance(conn,learner_id))
    except Exception as exc:
        conn.rollback()
        return result(False,f"Booking could not be completed: {exc}")

def cancel_booking(conn, member_id, booking_id):
    if not member_id or not booking_id:
        return result(False,"Missing member or booking.")
    try:
        conn.execute("BEGIN IMMEDIATE")
        booking = conn.execute("""
          SELECT b.*, s.start_at, o.title FROM bookings b
          JOIN slots s ON s.id=b.slot_id JOIN offers o ON o.id=b.offer_id
          WHERE b.id=? AND b.learner_id=?
        """,(booking_id,member_id)).fetchone()
        if not booking:
            conn.rollback(); return result(False,"Booking not found for this learner.")
        if booking["status"] != "Booked":
            conn.rollback(); return result(False,f"Cannot cancel a {booking['status']} session.")
        start = parse_dt(booking["start_at"])
        if not start or start <= now_utc():
            conn.rollback(); return result(False,"This session has already started; it can no longer be cancelled.")
        hours_left = (start-now_utc()).total_seconds()/3600
        refund = booking["cost"] if hours_left >= 2 else math.floor(booking["cost"]/2)
        created = iso(now_utc())
        conn.execute("UPDATE bookings SET status='Cancelled' WHERE id=?",(booking_id,))
        conn.execute(
          "INSERT INTO ledger(member_id,type,amount,booking_id,description,created_at) VALUES(?,?,?,?,?,?)",
          (member_id,"Refund",refund,booking_id,f"Cancellation refund for {booking['title']}",created)
        )
        conn.commit()
        return result(True,f"Session cancelled. Refund: {refund} credits. The slot is available again.",
                      refund=refund,balance=get_member_balance(conn,member_id))
    except Exception as exc:
        conn.rollback(); return result(False,f"Cancellation failed: {exc}")

def complete_booking(conn, mentor_id, booking_id):
    if not mentor_id or not booking_id:
        return result(False,"Missing member or booking.")
    try:
        conn.execute("BEGIN IMMEDIATE")
        booking = conn.execute("""
          SELECT b.*, s.start_at, o.title FROM bookings b
          JOIN slots s ON s.id=b.slot_id JOIN offers o ON o.id=b.offer_id
          WHERE b.id=? AND b.mentor_id=?
        """,(booking_id,mentor_id)).fetchone()
        if not booking:
            conn.rollback(); return result(False,"Booking not found on your mentor desk.")
        if booking["status"] == "Cancelled":
            conn.rollback(); return result(False,"Cancelled sessions cannot be completed.")
        if booking["status"] == "Completed":
            conn.rollback(); return result(False,"This session is already completed; credits were already awarded.")
        start = parse_dt(booking["start_at"])
        if not start or now_utc() < start:
            conn.rollback(); return result(False,"Session hasn't started yet. You can complete it at or after its start time.")
        created = iso(now_utc())
        conn.execute("UPDATE bookings SET status='Completed', completed_at=? WHERE id=?",(created,booking_id))
        conn.execute(
          "INSERT INTO ledger(member_id,type,amount,booking_id,description,created_at) VALUES(?,?,?,?,?,?)",
          (mentor_id,"Earning",booking["cost"],booking_id,f"Completed {booking['title']}",created)
        )
        conn.commit()
        return result(True,f"Session completed. You earned {booking['cost']} credits.",
                      balance=get_member_balance(conn,mentor_id))
    except Exception as exc:
        conn.rollback(); return result(False,f"Completion failed: {exc}")

def rate_booking(conn, learner_id, booking_id, rating):
    try:
        score = int(rating)
    except (TypeError,ValueError):
        return result(False,"Choose a rating from 1 to 5.")
    if score < 1 or score > 5:
        return result(False,"Rating must be between 1 and 5.")
    booking = conn.execute(
      "SELECT * FROM bookings WHERE id=? AND learner_id=?",(booking_id,learner_id)
    ).fetchone()
    if not booking:
        return result(False,"Booking not found for this learner.")
    if booking["status"] != "Completed":
        return result(False,"You can rate a session only after it is completed.")
    if conn.execute("SELECT 1 FROM ratings WHERE booking_id=?",(booking_id,)).fetchone():
        return result(False,"You have already rated this session. Only one rating is allowed.")
    try:
        conn.execute("INSERT INTO ratings(booking_id,offer_id,learner_id,score,created_at) VALUES(?,?,?,?,?)",
                     (booking_id,booking["offer_id"],learner_id,score,iso(now_utc())))
        conn.commit()
        return result(True,"Thanks! Your rating has been saved.")
    except Exception:
        conn.rollback()
        return result(False,"You have already rated this session. Only one rating is allowed.")

def create_offer(conn, member_id, data):
    title = str(data.get("title") or "").strip()
    category = str(data.get("category") or "").strip()
    level = str(data.get("level") or "").strip()
    try:
        duration = int(data.get("duration"))
        cost = int(data.get("cost"))
    except (TypeError,ValueError):
        return result(False,"Duration and credit cost are required numeric values.")
    if not title: return result(False,"Offer title cannot be empty.")
    if not category: return result(False,"Choose a category.")
    if level not in ("Beginner","Intermediate","Advanced"): return result(False,"Choose a valid level.")
    if duration not in (30,60): return result(False,"Duration must be 30 or 60 minutes.")
    if cost < 1 or cost > 5: return result(False,"Credit cost must be between 1 and 5.")
    raw_slots = data.get("slots")
    if not isinstance(raw_slots,list) or not raw_slots:
        return result(False,"Add at least one time slot.")
    parsed = []
    for value in raw_slots:
        dt = parse_dt(value)
        if not dt: return result(False,"One of the time slots has an invalid date or time.")
        if dt <= now_utc(): return result(False,"All time slots must be in the future.")
        parsed.append(dt)
    parsed.sort()
    for i, start in enumerate(parsed):
        end = start + timedelta(minutes=duration)
        for other in parsed[i+1:]:
            if other < end:
                return result(False,"Duplicate or overlapping time slots are not allowed for one offer.")
    if not member_id or not conn.execute("SELECT 1 FROM members WHERE id=?",(member_id,)).fetchone():
        return result(False,"Select a valid member before creating an offer.")
    offer_id = f"o-{int(time.time()*1000)}-{random.randint(100,999)}"
    conn.execute("INSERT INTO offers VALUES(?,?,?,?,?,?,?,?)",
                 (offer_id,member_id,title,category,level,duration,cost,iso(now_utc())))
    for i,start in enumerate(parsed):
        conn.execute("INSERT INTO slots VALUES(?,?,?,?)",
                     (f"{offer_id}-s{i+1}",offer_id,iso(start),iso(start+timedelta(minutes=duration))))
    conn.commit()
    return result(True,f"Offer created with {len(parsed)} time slot(s).",offer_id=offer_id)

def shift_booking_time(conn, mentor_id, booking_id, hours_from_now):
    try:
        hours = float(hours_from_now)
    except (TypeError,ValueError):
        return result(False,"Invalid demo time adjustment.")
    if hours < -72 or hours > 168:
        return result(False,"Demo adjustment must be between 72 hours ago and 7 days ahead.")
    booking = conn.execute(
      "SELECT b.*, s.id AS sid FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.id=? AND b.mentor_id=?",
      (booking_id,mentor_id)
    ).fetchone()
    if not booking:
        return result(False,"Booking not found on your mentor desk.")
    if booking["status"] != "Booked":
        return result(False,"Demo time adjustment is available only for Booked sessions.")
    start = now_utc() + timedelta(hours=hours)
    end = start + timedelta(minutes=conn.execute("SELECT duration FROM offers WHERE id=?",(booking["offer_id"],)).fetchone()["duration"])
    conn.execute("UPDATE slots SET start_at=?, end_at=? WHERE id=?",(iso(start),iso(end),booking["sid"]))
    conn.commit()
    return result(True,f"Demo time updated: session now starts {abs(hours):g} hours {'from now' if hours >= 0 else 'ago'}.",start_at=iso(start))

def reset_demo(conn):
    _clear_all(conn)
    _seed(conn)
    return result(True,"Demo data has been reset.")