# KECS: Offline Emergency Alerts over a Phone Hotspot

## Overview of the project

KECS is a locally hosted website for reporting emergencies and natural disasters. One Android phone (the **host**) runs the server and shares its hotspot. Everyone else joins that hotspot and opens the site in a browser. No Wi-Fi router, SIM or internet is needed.

**Anyone on the hotspot (no login) can:**

- read disaster notices
- send an alert with their name, the emergency (in their own words), floor, room and an optional message
- see whether their alert is "Sent" or "Picked up", and read replies

**The admin / rescue team (PIN login) can:**

- see incoming requests, newest first  (latest 100)
- mark requests as picked up and reply to them
- post and clear disaster notices
- view analytics: alerts by type, floor, room and hour, pick-up rate and response time
- delete all announcements, all user calls, or everything

**Limitations:** names are self-entered, so fake alerts are possible. The team shares one admin PIN. A sender who switches browsers or clears site data can no longer see their earlier alerts.

## Technologies used

| Technology | Used for |
|---|---|
| Python 3 and Flask | Web server and JSON API |
| SQLite | Database (`users`, `alerts`, `messages`, `notices`) |
| HTML (Jinja templates) and CSS | Pages and styling |
| JavaScript | Forms and live updates every 3 seconds |
| Werkzeug | Storing the admin PIN as a hash |
| Termux | Running the server on an Android phone |

## Setup and run  instructions

### 1. Install (Termux on the host phone)

```
pkg update
pkg install python git
pip install flask
termux-wake-lock
```

On a laptop, install Python 3 and run `pip install -r requirements.txt`.

### 2. Get the code and run it

```
git clone <repository-link> kecs
cd kecs
python app.py
```

Run these from the folder that contains `app.py`. The database `kecs.db` is created on the first run.

### 3. Connect other devices

1. Turn on the hotspot on the host phone.
2. Connect the other phone or laptop to it.
3. Find the **Gateway / Router** address in its Wi-Fi details (often `192.168.43.1`).
4. Open `http://<that-address>:5000` in the browser.

On the host itself, open `http://localhost:5000`.

### 4. Admin login

Tap **Admin** in the top right corner and enter the PIN (default `1234`). To change it, edit `ADMIN_PIN` in `app.py` and restart the server. After 5 wrong PINs, that device is locked out for one minute.

### 5. Demo data (optional)

```
python seed_demo.py
```

This adds 36 sample alerts for the analytics page. Remove them with **Delete all user calls** (this deletes real calls too).
