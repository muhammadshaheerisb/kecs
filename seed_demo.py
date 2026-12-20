"""
Fill the database with realistic DEMO alerts so the Analytics page has data.
Run once before a demo:   python seed_demo.py
(Use `python seed_demo.py --clear` to remove the demo rows first.)
"""
import random
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta

import app   # importing app creates the tables and the admin account

random.seed(7)
db = sqlite3.connect(app.DB_PATH)
if "--clear" in sys.argv:
    db.execute("DELETE FROM messages"); db.execute("DELETE FROM alerts")
admin_id = db.execute("SELECT id FROM users WHERE user_id='ADMIN'").fetchone()[0]

names = ["Ayesha", "Bilal", "Hamza", "Sara", "Usman", "Zainab", "Ali", "Hira", "Omar", "Maryam"]
types = ["fire"] * 4 + ["earthquake"] * 3 + ["medical"] * 6 + ["flood"] * 2 + ["landslide"] + ["someone fainted"]
fmt = "%Y-%m-%d %H:%M:%S"
base = datetime.now().replace(hour=8, minute=0, second=0, microsecond=0)

for i in range(36):
    floor = random.choice(list(app.ROOMS_BY_FLOOR))
    room = random.choice(app.ROOMS_BY_FLOOR[floor])
    created = base + timedelta(minutes=random.randint(0, 540))
    picked = random.random() < 0.85
    wait = random.randint(20, 240)
    cur = db.execute(
        "INSERT INTO alerts (token, sender_name, type, floor, room, message, status, created_at, picked_up_at, picked_up_by) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (secrets.token_urlsafe(12), random.choice(names), random.choice(types), floor, room,
         "Demo alert", "Picked up" if picked else "Sent", created.strftime(fmt),
         (created + timedelta(seconds=wait)).strftime(fmt) if picked else None,
         admin_id if picked else None))
    if picked and random.random() < 0.5:
        db.execute("INSERT INTO messages (alert_id, sender_id, body, created_at) VALUES (?,?,?,?)",
                   (cur.lastrowid, admin_id, "Team is on the way.", (created + timedelta(seconds=wait)).strftime(fmt)))
db.commit()
print("Added 36 demo alerts.")
