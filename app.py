"""
KECS - a locally run website for emergencies and natural disasters.

Run on the host phone:   python app.py
Other phones then open:  http://<host-phone-ip>:5000

Anyone on the hotspot can send an alert (name + floor + room + type).
Only the admin (rescue team) enters a PIN, to see all requests, reply to them
and post notices.
Everything is served from this one file + one SQLite database file.
"""
import os
import secrets
import sqlite3
import time
from datetime import datetime
from functools import wraps

from flask import (Flask, g, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("KECS_DB", os.path.join(BASE_DIR, "kecs.db"))   # KECS_DB lets tests use another file
KEY_PATH = os.path.join(BASE_DIR, "secret.key")

HOST = "0.0.0.0"   # 0.0.0.0 = accept connections from phones on the hotspot
PORT = 5000

ADMIN_PIN = "1234"      # <-- change this line to change the admin PIN
MAX_TRIES = 5           # wrong PINs allowed ...
LOCK_SECONDS = 60       # ... before that phone is locked out for a minute

ALERT_TYPES = ["flood", "earthquake", "fire", "landslide", "medical"]
NOTICE_TYPES = ALERT_TYPES + ["general"]

# The drop-down choices. Change this to change the menus.
# Each floor lists the rooms that are on it.
ROOMS_BY_FLOOR = {
    "Ground floor": ["CR %02d" % n for n in range(1, 8)],     # CR 01 ... CR 07
    "1st floor": ["CR %02d" % n for n in range(8, 16)],       # CR 08 ... CR 15
}
FLOORS = list(ROOMS_BY_FLOOR)


def load_secret_key():
    """Admin login cookies need a secret. Make one once, reuse it."""
    if not os.path.exists(KEY_PATH):
        with open(KEY_PATH, "w") as f:
            f.write(secrets.token_hex(32))
    with open(KEY_PATH) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = load_secret_key()

# ----------------------------------------------------------------------------
# Database (SQLite)
# ----------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (           -- just the one ADMIN account
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   TEXT NOT NULL UNIQUE,
    name      TEXT NOT NULL,
    pin_hash  TEXT NOT NULL                  -- PIN is stored hashed, never plain
);

CREATE TABLE IF NOT EXISTS alerts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    token         TEXT NOT NULL UNIQUE,      -- secret the sender's phone keeps,
                                             -- so it can look up its own alerts
    sender_name   TEXT NOT NULL,
    type          TEXT NOT NULL,
    floor         TEXT NOT NULL,
    room          TEXT NOT NULL,
    message       TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'Sent'
                  CHECK (status IN ('Sent', 'Picked up')),
    created_at    TEXT NOT NULL,
    picked_up_at  TEXT,
    picked_up_by  INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS messages (        -- team replies to an alert
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id    INTEGER NOT NULL REFERENCES alerts(id),
    sender_id   INTEGER NOT NULL REFERENCES users(id),
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notices (         -- disaster warnings posted by the team
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id     INTEGER NOT NULL REFERENCES users(id),
    type          TEXT NOT NULL,
    area          TEXT NOT NULL,
    instructions  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1
);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    """One database connection per request."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row      # lets us use row["name"]
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def migrate_old_database():
    """
    If kecs.db was made by an older version of KECS, keep it as kecs.db.old
    and start a fresh database (the table layout changed).
    """
    if not os.path.exists(DB_PATH):
        return
    db = sqlite3.connect(DB_PATH)
    try:
        columns = [row[1] for row in db.execute("PRAGMA table_info(alerts)")]
    finally:
        db.close()
    if columns and "token" not in columns:
        os.replace(DB_PATH, DB_PATH + ".old")
        print("Old database saved as kecs.db.old. Starting a fresh one.")


def init_db():
    """Create the tables and make sure the admin account uses ADMIN_PIN."""
    migrate_old_database()
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    row = db.execute("SELECT id, pin_hash FROM users WHERE user_id = 'ADMIN'").fetchone()
    new_hash = generate_password_hash(ADMIN_PIN, method="pbkdf2:sha256")
    if row is None:
        db.execute(
            "INSERT INTO users (user_id, name, pin_hash) VALUES ('ADMIN', 'Rescue Team', ?)",
            (new_hash,),
        )
    elif not check_password_hash(row[1], ADMIN_PIN):   # PIN was changed in app.py
        db.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (new_hash, row[0]))
    db.commit()
    db.close()


# ----------------------------------------------------------------------------
# Admin login helpers
# ----------------------------------------------------------------------------
def current_user():
    uid = session.get("uid")
    if uid is None:
        return None
    return get_db().execute(
        "SELECT id, user_id, name FROM users WHERE id = ?", (uid,)
    ).fetchone()


def admin_required(view):
    """Decorator: only someone who entered the admin PIN may use this."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            if request.path.startswith("/api/"):
                return jsonify(error="Please log in again."), 401
            return redirect(url_for("login"))
        g.user = user
        return view(*args, **kwargs)
    return wrapper


def clean(value, max_len):
    """Trim whitespace and cap the length of text typed by users."""
    return (value if isinstance(value, str) else "").strip()[:max_len]


def rows_to_dicts(cursor):
    return [dict(r) for r in cursor.fetchall()]


def attach_replies(db, alerts):
    """Add a 'replies' list to each alert dict (one query for all alerts)."""
    for a in alerts:
        a["replies"] = []
    if not alerts:
        return alerts
    by_id = {a["id"]: a for a in alerts}
    placeholders = ",".join("?" * len(by_id))   # "?,?,?" - safe, values are bound
    cursor = db.execute(
        "SELECT m.alert_id, m.body, m.created_at, u.name AS author "
        "FROM messages m JOIN users u ON u.id = m.sender_id "
        "WHERE m.alert_id IN (" + placeholders + ") ORDER BY m.id",
        list(by_id),
    )
    for r in cursor:
        by_id[r["alert_id"]]["replies"].append(
            {"body": r["body"], "created_at": r["created_at"], "author": r["author"]}
        )
    return alerts


# ----------------------------------------------------------------------------
# Pages (HTML)
# ----------------------------------------------------------------------------
@app.route("/")
def index():
    """The public page: notices + Send Alert form. No login."""
    return render_template(
        "home.html", user=None, alert_types=ALERT_TYPES,
        floors=FLOORS, rooms_by_floor=ROOMS_BY_FLOOR,
    )


failed_logins = {}      # phone's IP address -> (wrong tries so far, locked until time)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Admin login: just the PIN."""
    if current_user() is not None:
        return redirect(url_for("admin"))
    error = None
    if request.method == "POST":
        who = request.remote_addr
        tries, locked_until = failed_logins.get(who, (0, 0))
        if time.time() < locked_until:
            error = "Too many wrong PINs. Wait a minute and try again."
        else:
            row = get_db().execute(
                "SELECT * FROM users WHERE user_id = 'ADMIN'"
            ).fetchone()
            if row and check_password_hash(row["pin_hash"], request.form.get("pin", "")):
                failed_logins.pop(who, None)
                session.clear()
                session["uid"] = row["id"]
                return redirect(url_for("admin"))
            tries += 1
            if tries >= MAX_TRIES:
                failed_logins[who] = (0, time.time() + LOCK_SECONDS)
                error = "Too many wrong PINs. Wait a minute and try again."
            else:
                failed_logins[who] = (tries, 0)
                error = "Wrong PIN."
    return render_template("login.html", error=error, user=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin():
    return render_template("admin.html", user=g.user, notice_types=NOTICE_TYPES)


@app.route("/admin/analytics")
@admin_required
def analytics_page():
    return render_template("analytics.html", user=g.user)


# ----------------------------------------------------------------------------
# API (JSON) - the pages' JavaScript talks to these
# ----------------------------------------------------------------------------
@app.route("/api/notices")
def api_notices():
    """Public: every phone shows these."""
    cursor = get_db().execute(
        "SELECT n.id, n.type, n.area, n.instructions, n.created_at, u.name AS author "
        "FROM notices n JOIN users u ON u.id = n.author_id "
        "WHERE n.active = 1 ORDER BY n.id DESC LIMIT 20"
    )
    return jsonify(rows_to_dicts(cursor))


@app.route("/api/notices", methods=["POST"])
@admin_required
def api_post_notice():
    data = request.get_json(silent=True) or {}
    type_ = clean(data.get("type"), 20).lower()
    area = clean(data.get("area"), 100)
    instructions = clean(data.get("instructions"), 500)
    if type_ not in NOTICE_TYPES or not area or not instructions:
        return jsonify(error="Choose a type and fill in the area and instructions."), 400
    db = get_db()
    db.execute(
        "INSERT INTO notices (author_id, type, area, instructions, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (g.user["id"], type_, area, instructions, now()),
    )
    db.commit()
    return jsonify(ok=True), 201


@app.route("/api/notices/<int:notice_id>/clear", methods=["POST"])
@admin_required
def api_clear_notice(notice_id):
    db = get_db()
    db.execute("UPDATE notices SET active = 0 WHERE id = ?", (notice_id,))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/wipe", methods=["POST"])
@admin_required
def api_wipe_everything():
    """Admin only: permanently delete ALL alerts, replies and notices."""
    db = get_db()
    db.execute("DELETE FROM messages")      # replies first (they point at alerts)
    db.execute("DELETE FROM alerts")
    db.execute("DELETE FROM notices")
    # Make the numbering start again from 1 (the admin account is kept).
    db.execute("DELETE FROM sqlite_sequence WHERE name IN ('messages', 'alerts', 'notices')")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/wipe/notices", methods=["POST"])
@admin_required
def api_wipe_notices():
    """Admin only: permanently delete ALL notices (alerts are untouched)."""
    db = get_db()
    db.execute("DELETE FROM notices")
    db.execute("DELETE FROM sqlite_sequence WHERE name = 'notices'")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/wipe/alerts", methods=["POST"])
@admin_required
def api_wipe_alerts():
    """Admin only: permanently delete ALL user alerts and their replies
    (notices are untouched)."""
    db = get_db()
    db.execute("DELETE FROM messages")      # replies first (they point at alerts)
    db.execute("DELETE FROM alerts")
    db.execute("DELETE FROM sqlite_sequence WHERE name IN ('messages', 'alerts')")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/alerts", methods=["POST"])
def api_send_alert():
    """Public: anyone on the hotspot can send an alert."""
    data = request.get_json(silent=True) or {}
    name = clean(data.get("name"), 60)
    type_ = clean(data.get("type"), 40)            # free text, written by the sender
    floor = clean(data.get("floor"), 20)
    room = clean(data.get("room"), 20)
    message = clean(data.get("message"), 500)      # optional

    if not name:
        return jsonify(error="Please enter your name."), 400
    if not type_:
        return jsonify(error="Please write what the emergency is."), 400
    if room not in ROOMS_BY_FLOOR.get(floor, []):      # room must be on that floor
        return jsonify(error="Choose your floor and a room on that floor."), 400

    token = secrets.token_urlsafe(12)
    db = get_db()
    cursor = db.execute(
        "INSERT INTO alerts (token, sender_name, type, floor, room, message, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (token, name, type_, floor, room, message, now()),
    )
    db.commit()
    return jsonify(ok=True, id=cursor.lastrowid, token=token), 201


@app.route("/api/my-alerts", methods=["POST"])
def api_my_alerts():
    """
    Public, but only for alerts whose secret token the phone sends.
    (The browser remembers the tokens of alerts it sent.)
    """
    data = request.get_json(silent=True) or {}
    tokens = data.get("tokens")
    if not isinstance(tokens, list):
        tokens = []
    tokens = [t for t in tokens if isinstance(t, str)][:50]
    if not tokens:
        return jsonify([])
    db = get_db()
    placeholders = ",".join("?" * len(tokens))
    cursor = db.execute(
        "SELECT id, type, floor, room, message, status, created_at, picked_up_at "
        "FROM alerts WHERE token IN (" + placeholders + ") ORDER BY id DESC",
        tokens,
    )
    return jsonify(attach_replies(db, rows_to_dicts(cursor)))


@app.route("/api/inbox")
@admin_required
def api_inbox():
    db = get_db()
    cursor = db.execute(
        "SELECT id, sender_name, type, floor, room, message, status, "
        "       created_at, picked_up_at "
        "FROM alerts ORDER BY id DESC LIMIT 100"
    )
    return jsonify(attach_replies(db, rows_to_dicts(cursor)))


def count_by(rows, key):
    """[{'label': ..., 'count': ...}] sorted from most to least common."""
    counts = {}
    for r in rows:
        counts[key(r)] = counts.get(key(r), 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"label": label, "count": n} for label, n in ordered]


@app.route("/api/analytics")
@admin_required
def api_analytics():
    """Admin only: summary numbers for the Analytics page (computed live)."""
    rows = get_db().execute(
        "SELECT type, floor, room, status, created_at, picked_up_at FROM alerts"
    ).fetchall()
    fmt = "%Y-%m-%d %H:%M:%S"

    waits = []                                   # seconds from Sent -> Picked up
    for r in rows:
        if r["picked_up_at"]:
            secs = (datetime.strptime(r["picked_up_at"], fmt)
                    - datetime.strptime(r["created_at"], fmt)).total_seconds()
            waits.append(max(secs, 0))

    by_hour = [0] * 24
    for r in rows:
        by_hour[int(r["created_at"][11:13])] += 1

    total = len(rows)
    picked = sum(1 for r in rows if r["status"] == "Picked up")
    return jsonify(
        total=total,
        picked_up=picked,
        waiting=total - picked,
        avg_response_seconds=round(sum(waits) / len(waits)) if waits else None,
        fastest_response_seconds=round(min(waits)) if waits else None,
        by_type=count_by(rows, lambda r: r["type"].strip().lower()),
        by_floor=count_by(rows, lambda r: r["floor"]),
        by_room=count_by(rows, lambda r: r["room"])[:8],
        by_hour=by_hour,
    )


def mark_picked_up(db, alert_id, team_user_id):
    """Set an alert to 'Picked up' (only if it is still 'Sent')."""
    db.execute(
        "UPDATE alerts SET status = 'Picked up', picked_up_at = ?, picked_up_by = ? "
        "WHERE id = ? AND status = 'Sent'",
        (now(), team_user_id, alert_id),
    )


@app.route("/api/alerts/<int:alert_id>/pickup", methods=["POST"])
@admin_required
def api_pickup(alert_id):
    db = get_db()
    if db.execute("SELECT 1 FROM alerts WHERE id = ?", (alert_id,)).fetchone() is None:
        return jsonify(error="Alert not found."), 404
    mark_picked_up(db, alert_id, g.user["id"])
    db.commit()
    return jsonify(ok=True)


@app.route("/api/alerts/<int:alert_id>/reply", methods=["POST"])
@admin_required
def api_reply(alert_id):
    data = request.get_json(silent=True) or {}
    body = clean(data.get("body"), 500)
    if not body:
        return jsonify(error="Write a reply first."), 400
    db = get_db()
    if db.execute("SELECT 1 FROM alerts WHERE id = ?", (alert_id,)).fetchone() is None:
        return jsonify(error="Alert not found."), 404
    db.execute(
        "INSERT INTO messages (alert_id, sender_id, body, created_at) VALUES (?, ?, ?, ?)",
        (alert_id, g.user["id"], body, now()),
    )
    mark_picked_up(db, alert_id, g.user["id"])   # replying counts as picking it up
    db.commit()
    return jsonify(ok=True), 201


# ----------------------------------------------------------------------------
# Start
# ----------------------------------------------------------------------------
init_db()

if __name__ == "__main__":
    print("KECS is running. On the host phone open http://localhost:%d" % PORT)
    print("Other phones on the hotspot open http://<host-phone-ip>:%d" % PORT)
    # threaded=True lets several phones use the server at the same moment
    app.run(host=HOST, port=PORT, threaded=True)
