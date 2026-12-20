# KECS - offline emergency alerts over a phone hotspot

One Android phone (the **host**) runs the Python server and shares its hotspot.
Everyone else joins that hotspot and opens the site in a browser. No Wi-Fi router,
SIM or internet is needed.

**How people use it**

- **Anyone on the hotspot (no login):** open the site, read disaster notices,
  and fill in Send Alert: your name, what the emergency is (typed in your own words), floor (Ground / 1st),
  room (Ground: CR 01 - CR 07, 1st: CR 08 - CR 15) and an optional message. The sender's
  browser remembers its alerts, so it can show "Sent" / "Picked up" and replies.
- **Admin / rescue team (PIN):** tap the **Admin** button in the top right
  corner and enter the PIN (default `1234`). The admin panel shows every
  request (newest first, with name, room and floor). The admin can mark a
  request Picked up, reply to it, and post disaster notices.

## Files

| File | What it is |
|---|---|
| `app.py` | Flask server: pages, alert routes, SQLite tables |
| `templates/*.html` | The pages (public home, admin PIN page, admin panel) |
| `static/style.css` | Look of the pages |
| `static/app.js` | Live refresh, Send Alert form, team buttons |
| `kecs.db` | The SQLite database (created on first run) |

## 1. Set up the host phone (Termux)

```
pkg update
pkg install python unzip
pip install flask
termux-setup-storage      # tap Allow
termux-wake-lock          # keeps the phone awake while the server runs
```

Copy and unzip the project in Termux's home folder, then start it:

```
cp ~/storage/downloads/kecs.zip ~
unzip kecs.zip
cd kecs
python app.py
```

**Updating from the older login version:** unzip the new files over the old
`kecs` folder (or into a fresh one) and run `python app.py`. An old `kecs.db`
is automatically kept as `kecs.db.old` and a fresh one is created.

## 2. The admin PIN

The admin PIN is set by one line near the top of `app.py`:

```
ADMIN_PIN = "1234"
```

Change it, save, and restart `python app.py`. After 5 wrong PINs from one
phone, that phone is locked out for a minute (a 4-digit PIN could otherwise be
guessed by trying every number).

## 3. Connect the other phones

1. On the host phone turn on the hotspot.
2. On a connected phone/laptop find the **Gateway / Router** address in the
   Wi-Fi details (laptop: `ipconfig`, "Default Gateway"). Often `192.168.43.1`.
3. Open `http://<that-address>:5000` (http, not https; include `:5000`).

On the host phone itself, `http://localhost:5000` also works.

## Changing the menus

At the top of `app.py`: `ROOMS_BY_FLOOR` (which rooms are on which floor) and `ALERT_TYPES`.

## How it works (for the report)

- **Flask** serves the pages and a small JSON API (`/api/...`).
- **SQLite** keeps four tables: `users` (just the one admin account), `alerts`
  (name, type, floor, room, message, status, times), `messages` (team replies),
  `notices` (disaster warnings). The admin PIN is stored hashed.
- Each alert gets a random secret **token**. The sender's browser keeps it in
  localStorage and uses it to look up only its own alerts.
- **JavaScript** asks the server for new data every 3 seconds, so notices and
  alert statuses update without reloading.
- An alert is `Sent` until the team marks it `Picked up` (replying also picks
  it up). All SQL uses `?` placeholders and all text is shown with
  `textContent`.

## Clearing the dashboard

At the bottom of the Admin page, each button asks for a confirmation and then permanently deletes:

- **Delete all announcements**: every notice. User calls stay.
- **Delete all user calls**: every request and the replies to it. Announcements stay.
- **Clear everything**: all of the above. The admin PIN is kept.

## Limitations to mention

- Anyone on the hotspot can send an alert (the name is self-entered), so
  fake or spam alerts are possible. The admin panel keeps the time and room.
- There is one shared admin PIN, so replies are shown as "Rescue Team".
- A sender who switches browsers or clears site data loses sight of their
  earlier alerts' status (the team still has them).

## Test checklist (Week 5)

- [ ] Page opens from a second phone/laptop with no SIM, Wi-Fi or mobile data
- [ ] Alert sent -> appears in admin panel -> Picked up -> sender sees it (< 1 min)
- [ ] Notice posted -> shows on every device within a few seconds
- [ ] Admin PIN works; the admin panel is not reachable without it
- [ ] Walk away from the host until "Lost connection" appears (range test)
- [ ] Several devices at once

## Analytics (admin)

Admin panel -> **View analytics** shows alerts by type, floor, room and hour,
the % picked up and the average response time. `python seed_demo.py` adds
36 demo alerts so the charts have data for a demo (delete them afterwards with the
"Delete all user calls" button).
