from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
import uuid
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "skillswap-demo-secret-change-me")
DB_PATH = Path(os.environ.get("DATABASE_PATH", "skillswap.db"))

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def now():
    return datetime.now().replace(second=0, microsecond=0)

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS members(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS offers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mentor_id INTEGER NOT NULL REFERENCES members(id),
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            level TEXT NOT NULL,
            duration INTEGER NOT NULL,
            cost INTEGER NOT NULL CHECK(cost BETWEEN 1 AND 5)
        );
        CREATE TABLE IF NOT EXISTS slots(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id INTEGER NOT NULL REFERENCES offers(id),
            starts_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS bookings(
            id TEXT PRIMARY KEY,
            slot_id INTEGER NOT NULL REFERENCES slots(id),
            offer_id INTEGER NOT NULL REFERENCES offers(id),
            learner_id INTEGER NOT NULL REFERENCES members(id),
            mentor_id INTEGER NOT NULL REFERENCES members(id),
            starts_at TEXT NOT NULL,
            duration INTEGER NOT NULL,
            cost INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Booked',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ledger(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL REFERENCES members(id),
            amount INTEGER NOT NULL,
            kind TEXT NOT NULL,
            booking_id TEXT,
            created_at TEXT NOT NULL,
            note TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ratings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id TEXT UNIQUE NOT NULL REFERENCES bookings(id),
            offer_id INTEGER NOT NULL REFERENCES offers(id),
            learner_id INTEGER NOT NULL REFERENCES members(id),
            score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
            created_at TEXT NOT NULL
        );
        """)
        if con.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 0:
            names = ["Aman Sharma", "Rahul Verma", "Priya Singh", "Neha Gupta"]
            con.executemany("INSERT INTO members(name) VALUES(?)", [(n,) for n in names])
            for member_id in range(1, 5):
                con.execute("INSERT INTO ledger(member_id,amount,kind,created_at,note) VALUES(?,10,'Welcome',?,'Starting credits')",
                            (member_id, now().isoformat()))
            sample = [
                ("Python Basics","Programming","Beginner",60,3),("Web Design with HTML","Programming","Beginner",60,2),
                ("Java Fundamentals","Programming","Intermediate",60,4),("Excel for Beginners","Productivity","Beginner",30,2),
                ("Canva Graphic Design","Design","Beginner",60,3),("Public Speaking","Communication","Intermediate",30,2),
                (" guitar Basics","Music","Beginner",60,3),("Video Editing","Design","Intermediate",60,4),
                ("Data Structures","Programming","Advanced",60,5),("English Conversation","Language","Beginner",30,2),
                ("PowerPoint Skills","Productivity","Beginner",30,1),("Photography Basics","Creative","Intermediate",60,3)
            ]
            base = now() + timedelta(days=1)
            for i, item in enumerate(sample):
                title, category, level, duration, cost = item
                mentor = (i % 4) + 1
                cur = con.execute("INSERT INTO offers(mentor_id,title,category,level,duration,cost) VALUES(?,?,?,?,?,?)",
                                  (mentor,title.strip(),category,level,duration,cost))
                offer_id = cur.lastrowid
                for day in range(1, 6):
                    start = (base + timedelta(days=day-1)).replace(hour=10 + (i % 5), minute=0)
                    con.execute("INSERT INTO slots(offer_id,starts_at) VALUES(?,?)", (offer_id,start.isoformat()))

def balance(con, member_id):
    row = con.execute("SELECT COALESCE(SUM(amount),0) AS total FROM ledger WHERE member_id=?", (member_id,)).fetchone()
    return row["total"]

def active_bookings(con, learner_id):
    return con.execute("SELECT * FROM bookings WHERE learner_id=? AND status='Booked'", (learner_id,)).fetchall()

def slot_is_available(con, slot_id):
    return con.execute("""SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status IN ('Booked','Completed')""",
                       (slot_id,)).fetchone()[0] == 0

@app.route("/")
def index():
    con = db()
    members = con.execute("SELECT * FROM members ORDER BY name").fetchall()
    try:
        member_id = int(request.args.get("member", members[0]["id"]))
    except (ValueError, TypeError):
        member_id = members[0]["id"]
    if not con.execute("SELECT id FROM members WHERE id=?", (member_id,)).fetchone():
        member_id = members[0]["id"]
    current = con.execute("SELECT * FROM members WHERE id=?", (member_id,)).fetchone()
    q = request.args.get("q","").strip()
    category = request.args.get("category","")
    level = request.args.get("level","")
    sort = request.args.get("sort","rating")
    sql = """SELECT o.*, m.name mentor,
      (SELECT COUNT(*) FROM ratings r WHERE r.offer_id=o.id) rating_count,
      (SELECT AVG(score) FROM ratings r WHERE r.offer_id=o.id) rating,
      (SELECT COUNT(*) FROM slots s WHERE s.offer_id=o.id AND s.starts_at>? AND NOT EXISTS
       (SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status IN ('Booked','Completed'))) open_slots
      FROM offers o JOIN members m ON m.id=o.mentor_id WHERE 1=1"""
    args = [now().isoformat()]
    if q:
        sql += " AND (o.title LIKE ? OR m.name LIKE ?)"
        args += [f"%{q}%",f"%{q}%"]
    if category:
        sql += " AND o.category=?"; args.append(category)
    if level:
        sql += " AND o.level=?"; args.append(level)
    order = {"cost":"o.cost ASC","rating":"COALESCE(rating,0) DESC","title":"o.title ASC"}.get(sort,"COALESCE(rating,0) DESC")
    offers = con.execute(sql+" ORDER BY "+order, args).fetchall()
    slots_by_offer = {}
    for offer in offers:
        slots_by_offer[offer["id"]] = con.execute("""SELECT s.id,s.starts_at FROM slots s
            WHERE s.offer_id=? AND s.starts_at>? AND NOT EXISTS
            (SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status IN ('Booked','Completed'))
            ORDER BY s.starts_at""", (offer["id"], now().isoformat())).fetchall()
    categories = [r["category"] for r in con.execute("SELECT DISTINCT category FROM offers ORDER BY category")]
    wallet = balance(con, member_id)
    ledger = con.execute("SELECT * FROM ledger WHERE member_id=? ORDER BY id DESC LIMIT 12",(member_id,)).fetchall()
    sessions = con.execute("""SELECT b.*,o.title,m.name mentor_name,l.name learner_name,
        EXISTS(SELECT 1 FROM ratings r WHERE r.booking_id=b.id) rated
        FROM bookings b JOIN offers o ON o.id=b.offer_id
        JOIN members m ON m.id=b.mentor_id JOIN members l ON l.id=b.learner_id
        WHERE b.learner_id=? OR b.mentor_id=? ORDER BY b.starts_at DESC""",(member_id,member_id)).fetchall()
    mentor_bookings = con.execute("""SELECT b.*,o.title,l.name learner_name FROM bookings b
        JOIN offers o ON o.id=b.offer_id JOIN members l ON l.id=b.learner_id
        WHERE b.mentor_id=? ORDER BY b.starts_at""",(member_id,)).fetchall()
    con.close()
    return render_template("index.html", members=members, current=current, offers=offers,
        categories=categories, slots_by_offer=slots_by_offer, wallet=wallet, ledger=ledger, sessions=sessions,
        mentor_bookings=mentor_bookings, q=q, category=category, level=level, sort=sort,
        now=now().isoformat())

@app.post("/switch")
def switch_member():
    return redirect(url_for("index", member=request.form.get("member",1)))

@app.post("/book/<int:slot_id>")
def book(slot_id):
    member_id = int(request.form.get("member_id",1))
    con = db()
    try:
        con.execute("BEGIN IMMEDIATE")
        slot = con.execute("""SELECT s.*,o.id offer_id,o.mentor_id,o.cost,o.duration,o.title
            FROM slots s JOIN offers o ON o.id=s.offer_id WHERE s.id=?""",(slot_id,)).fetchone()
        if not slot:
            raise ValueError("That time slot does not exist.")
        start = datetime.fromisoformat(slot["starts_at"])
        if start <= now():
            raise ValueError("This time slot is in the past.")
        if member_id == slot["mentor_id"]:
            raise ValueError("You cannot book your own offer.")
        if not slot_is_available(con, slot_id):
            raise ValueError("Sorry, this slot has already been taken.")
        if balance(con,member_id) < slot["cost"]:
            raise ValueError("Not enough credits in your wallet.")
        active = active_bookings(con,member_id)
        if len(active) >= 3:
            raise ValueError("You already have 3 active bookings.")
        end = start + timedelta(minutes=slot["duration"])
        for b in active:
            b_start = datetime.fromisoformat(b["starts_at"])
            b_end = b_start + timedelta(minutes=b["duration"])
            if start < b_end and b_start < end:
                raise ValueError("This session overlaps another active booking.")
        booking_id = uuid.uuid4().hex[:10].upper()
        con.execute("""INSERT INTO bookings(id,slot_id,offer_id,learner_id,mentor_id,starts_at,duration,cost,status,created_at)
            VALUES(?,?,?,?,?,?,?,?, 'Booked',?)""",
            (booking_id,slot_id,slot["offer_id"],member_id,slot["mentor_id"],start.isoformat(),
             slot["duration"],slot["cost"],now().isoformat()))
        con.execute("INSERT INTO ledger(member_id,amount,kind,booking_id,created_at,note) VALUES(?,?,'Booking',?,?,?)",
                    (member_id,-slot["cost"],booking_id,now().isoformat(),"Booked "+slot["title"]))
        con.commit()
        flash("Booking confirmed! Your booking ID is "+booking_id, "success")
    except ValueError as e:
        con.rollback(); flash(str(e),"error")
    except Exception:
        con.rollback(); flash("Booking failed. Please try again.","error")
    finally:
        con.close()
    return redirect(url_for("index",member=member_id))

@app.post("/cancel/<booking_id>")
def cancel(booking_id):
    member_id = int(request.form.get("member_id",1))
    con = db()
    try:
        con.execute("BEGIN IMMEDIATE")
        b = con.execute("SELECT * FROM bookings WHERE id=?",(booking_id,)).fetchone()
        if not b or b["learner_id"] != member_id:
            raise ValueError("Booking not found for this learner.")
        if b["status"] != "Booked":
            raise ValueError("Only booked sessions can be cancelled.")
        hours = (datetime.fromisoformat(b["starts_at"])-now()).total_seconds()/3600
        refund = b["cost"] if hours >= 2 else b["cost"]//2
        con.execute("UPDATE bookings SET status='Cancelled' WHERE id=?",(booking_id,))
        con.execute("INSERT INTO ledger(member_id,amount,kind,booking_id,created_at,note) VALUES(?,?,'Refund',?,?,?)",
                    (member_id,refund,booking_id,now().isoformat(),"Cancellation refund"))
        con.commit()
        flash(f"Session cancelled. {refund} credits refunded.","success")
    except ValueError as e:
        con.rollback(); flash(str(e),"error")
    finally:
        con.close()
    return redirect(url_for("index",member=member_id))

@app.post("/complete/<booking_id>")
def complete(booking_id):
    member_id = int(request.form.get("member_id",1))
    con = db()
    try:
        con.execute("BEGIN IMMEDIATE")
        b = con.execute("SELECT * FROM bookings WHERE id=?",(booking_id,)).fetchone()
        if not b or b["mentor_id"] != member_id:
            raise ValueError("Booking not found for this mentor.")
        if b["status"] != "Booked":
            raise ValueError("Only booked sessions can be completed.")
        if datetime.fromisoformat(b["starts_at"]) > now():
            raise ValueError("You can complete a session only after its start time.")
        con.execute("UPDATE bookings SET status='Completed' WHERE id=?",(booking_id,))
        con.execute("INSERT INTO ledger(member_id,amount,kind,booking_id,created_at,note) VALUES(?,?,'Earning',?,?,?)",
                    (member_id,b["cost"],booking_id,now().isoformat(),"Completed teaching session"))
        con.commit()
        flash(f"Session completed. You earned {b['cost']} credits.","success")
    except ValueError as e:
        con.rollback(); flash(str(e),"error")
    finally:
        con.close()
    return redirect(url_for("index",member=member_id))

@app.post("/rate/<booking_id>")
def rate(booking_id):
    member_id = int(request.form.get("member_id",1))
    try:
        score = int(request.form.get("score",0))
        if score < 1 or score > 5: raise ValueError()
        with db() as con:
            b = con.execute("SELECT * FROM bookings WHERE id=? AND learner_id=?",(booking_id,member_id)).fetchone()
            if not b or b["status"] != "Completed":
                flash("Only completed sessions can be rated.","error")
            else:
                con.execute("INSERT INTO ratings(booking_id,offer_id,learner_id,score,created_at) VALUES(?,?,?,?,?)",
                            (booking_id,b["offer_id"],member_id,score,now().isoformat()))
                flash("Thank you! Your rating was saved.","success")
    except (ValueError, sqlite3.IntegrityError):
        flash("Rating must be 1–5, and each session can be rated only once.","error")
    return redirect(url_for("index",member=member_id))

@app.post("/offer")
def create_offer():
    member_id = int(request.form.get("member_id",1))
    title = request.form.get("title","").strip()
    category = request.form.get("category","").strip()
    level = request.form.get("level","")
    try:
        duration = int(request.form.get("duration",0))
        cost = int(request.form.get("cost",0))
        starts = datetime.fromisoformat(request.form.get("starts_at",""))
        if not title or not category or level not in ("Beginner","Intermediate","Advanced"):
            raise ValueError()
        if duration not in (30,60) or cost not in range(1,6) or starts <= now():
            raise ValueError()
        with db() as con:
            cur = con.execute("INSERT INTO offers(mentor_id,title,category,level,duration,cost) VALUES(?,?,?,?,?,?)",
                              (member_id,title,category,level,duration,cost))
            con.execute("INSERT INTO slots(offer_id,starts_at) VALUES(?,?)",(cur.lastrowid,starts.isoformat()))
        flash("Your skill offer has been published!","success")
    except (ValueError, TypeError):
        flash("Please enter valid details and at least one future time slot.","error")
    return redirect(url_for("index",member=member_id))

@app.post("/reset")
def reset():
    DB_PATH.unlink(missing_ok=True)
    init_db()
    flash("Demo data has been reset.","success")
    return redirect(url_for("index"))

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)), debug=False)
