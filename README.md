# SHEGUARD – Women Safety & Emergency Assistance Platform

**Tagline:** *Your Safety, Our Priority*  
**Description:** *Instant Help. Trusted Support. Safer Tomorrow.*

SHEGUARD is a full-stack, real-time women safety and emergency dispatch web application built with **Python 3, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-SocketIO, SQLite, Bootstrap 5, Leaflet.js (OpenStreetMap), Geopy/Haversine, and Chart.js**.

## Key Features

- **Landing Page (`/`)**: Hero banner, platform overview, 3-step workflow, safety features, emergency helplines, preparedness tips, and a persistent Support Contact form.
- **Three Role-Based Dashboards**:
  1. **Woman / Personal User (`/user/dashboard`, `/user/profile`, `/user/history`)**:
     - Prominent one-tap red SOS button with browser Geolocation capture.
     - Unique emergency Alert ID (`SHG-YYYYMMDD-XXXXXX`), timestamp, status tracking, and instant dispatch to nearby verified volunteers & trusted emergency contacts.
     - Live interactive Leaflet map showing current position, movement trail, and nearby verified volunteers.
     - Immediate termination of live location sharing when resolved ("I Am Safe") or cancelled.
     - Personal safety profile with optional blood group, trusted emergency contacts CRUD, and EXIF-stripped profile photo upload.
  2. **Verified Volunteer / Responder (`/volunteer/dashboard`, `/volunteer/history`)**:
     - Duty availability selector (`available`, `busy`, `offline`) and GPS coordinate sync.
     - Real-time Socket.IO incoming SOS dispatch feed ranked by geodesic distance.
     - Interactive tactical map & full response workflow (`Accept`, `Mark En Route`, `Resolve`).
  3. **Admin / Support Command Center (`/admin/dashboard`, `/admin/volunteers`, `/admin/users`, `/admin/messages`, `/admin/logs`)**:
     - Real-time KPIs, live operations map, and **Chart.js** analytics (7-day alert trend & status breakdown).
     - Manual volunteer dispatch assignment, volunteer verification approvals, user suspension controls, contact inbox, and Python emergency audit log viewer (`logs/sheguard_events.log`).

## Setup & Running Locally

```powershell
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:5000` in your browser.

## Demo Accounts (Seeded Automatically on First Run)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Woman / User** | `ananya@sheguard.org` | `User@123` |
| **Verified Volunteer** | `kavita.volunteer@sheguard.org` | `Volunteer@123` |
| **Admin / Command** | `admin@sheguard.org` | `Admin@123` |

## Optional SMTP Configuration

Set these environment variables to enable live SMTP email alerts (otherwise email dispatches are safely recorded to the database & `logs/sheguard_events.log`):

- `MAIL_SERVER`, `MAIL_PORT` (default `587`), `MAIL_USE_TLS` (default `true`)
- `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`
- `SECRET_KEY` (required in production)

## Running Tests

```powershell
pytest -v
```
