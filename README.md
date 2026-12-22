# KECS

**KECS (Keces Emergency Communication System)** is a lightweight, offline emergency reporting and rescue coordination website. It runs on a single Android phone or laptop and is accessible to nearby devices through a phone hotspot.

An internet connection, mobile signal, and Wi-Fi router are not required.

## Features

### Emergency reporting
- Submit alerts for floods, earthquakes, fires, landslides, or medical emergencies
- Include a name, floor, room, and optional message
- Track alert status: **Sent** or **Picked up**
- View rescue team replies

### Rescue team dashboard
- Review incoming alerts in newest-first order
- Mark alerts as picked up
- Reply to individual reports
- Publish and clear disaster notices
- View alert and response analytics
- Delete announcements, alerts, or all stored project data

### Offline operation
- Flask serves the website locally
- SQLite stores alerts, notices, replies, and team information
- Devices connect through the host phone's hotspot
- Live updates refresh automatically in the browser

## Screenshots

| Home | Alert form | Sent alert |
|---|---|---|
| ![KECS home](docs/screenshots/home.png) | ![KECS form](docs/screenshots/form.png) | ![Sent alert](docs/screenshots/sent.png) |

| Rescue inbox | Analytics |
|---|---|
| ![Rescue team inbox](docs/screenshots/inbox.png) | ![KECS analytics](docs/screenshots/analytics.png) |

## Technology

| Component | Technology |
|---|---|
| Backend | Python 3, Flask |
| Database | SQLite |
| Frontend | HTML, Jinja templates, CSS, JavaScript |
| Security | Werkzeug password hashing |
| Android runtime | Termux |

## Project structure

```text
kecs/
├── app.py                  # Flask application, API, database, and routes
├── seed_demo.py            # Optional demo data generator
├── requirements.txt        # Python dependencies
├── static/
│   ├── app.js              # Browser refresh and interaction logic
│   └── style.css
├── templates/
│   ├── base.html
│   ├── home.html
│   ├── login.html
│   ├── admin.html
│   └── analytics.html
└── docs/
    ├── screenshots/
    ├── KECS_Project_Report.docx
    └── KECS_ICT_Presentation.pptx
```

## Running KECS

### Prerequisites

- Python 3
- Flask

Install Flask with:

```bash
pip install -r requirements.txt
```

### Start the server

From the project directory:

```bash
python app.py
```

The application listens on port `5000` and creates `kecs.db` automatically on the first run.

Open it locally at:

```text
http://localhost:5000
```

## Connect other devices

1. Start KECS on the host phone or laptop.
2. Turn on the phone hotspot.
3. Connect the other devices to that hotspot.
4. Find the host device's hotspot gateway or IP address.
5. Open `http://<host-ip>:5000` in the browser.

Android hotspots commonly use addresses such as `192.168.43.1`, but the actual gateway address shown in the connected device's network settings should be used.

## Termux setup

The project can be run directly on an Android phone with Termux:

```bash
pkg update
pkg install python git
pip install -r requirements.txt
termux-wake-lock
python app.py
```

Termux keeps the server running more reliably when wake-lock is enabled.

## Admin access

Open **Admin** in the navigation and enter the rescue team PIN.

The default PIN is:

```text
1234
```

Change `ADMIN_PIN` near the top of `app.py` before deployment:

```python
ADMIN_PIN = "replace-with-a-private-pin"
```

Restart the server after changing the PIN. Wrong PIN attempts are limited to five within a minute.

## Demo data

To add sample alerts for testing the dashboard and analytics:

```bash
python seed_demo.py
```

The demo data can be removed from the admin dashboard by selecting **Delete all user calls**.

## Configuration

- Change the listening address or port by editing `HOST` and `PORT` in `app.py`.
- Change the admin PIN by editing `ADMIN_PIN`.
- Set `KECS_DB` to use a different SQLite database path, which is useful for testing.
- The application stores its Flask session key in `secret.key`.

## Important limitations

- KECS is intended for a trusted local hotspot, not as a public emergency service.
- Alert names are user-entered and cannot independently verify identity.
- The rescue team shares one admin PIN.
- A sender using a different browser or clearing browser data may lose access to the sender token used to track earlier alerts.
- Database, session key, and application files should be kept private and backed up regularly.
