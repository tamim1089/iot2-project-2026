# CEN425 Secure Attendance System

A university attendance system that actually tries to stop buddy-punching. Students scan a personal QR code and then look into a camera for face verification — both have to match before attendance is logged. Built around a Raspberry Pi at the classroom door, Supabase as the live database, and a small React console the teacher can check from a phone or laptop.

This was built as the final submission for CEN425. It's a working system, not a toy demo — it's meant to actually run in a classroom on real hardware.

## Overview

![System overview](diagrams/overview.png)

## Why two-factor attendance

QR-only attendance is trivial to cheat — anyone can screenshot a friend's code and text it to them. Face-only systems struggle with lighting, angle, and false positives in a crowded doorway. So this project pairs both: the QR code proves *identity claim*, the face scan proves *the person behind the claim is actually present*. A student can't sign in for a friend unless they also show up wearing their friend's face.

Under the hood:

- QR payloads are HMAC-SHA256 signed (studentID + sessionID + secret), so they can't be forged or replayed for a different session.
- Face detection runs on **YuNet**, face verification on **SFace** (128-D embeddings, cosine similarity ≥ 0.38 counts as a match).
- Registration is supervised — a teacher or admin has to be the one who binds a face to a student ID. The scanner itself never registers new faces, it only ever checks them against what's already on file.

## How a scan actually happens

```mermaid
sequenceDiagram
    participant S as Student
    participant PIR as PIR Sensor
    participant Pi as Raspberry Pi Service
    participant Cam as Camera
    participant DB as Supabase
    participant LCD as LCD / LEDs

    S->>PIR: Walks up to the scanner
    PIR->>Pi: Motion detected (GPIO4 HIGH)
    Pi->>LCD: "Show QR code"
    S->>Cam: Presents QR code
    Cam->>Pi: Decode + verify HMAC signature
    alt QR invalid or expired
        Pi->>LCD: Reject (red LED)
        Pi->>DB: Log anomaly
    else QR valid
        Pi->>LCD: "Look at camera"
        S->>Cam: Faces the lens
        Cam->>Pi: YuNet detect -> SFace embed
        Pi->>Pi: Compare cosine similarity vs stored template
        alt Similarity >= 0.38 and score >= threshold
            Pi->>DB: Write attendance (on-time / late)
            Pi->>LCD: Accept (green LED)
        else No match / timeout
            Pi->>LCD: Reject (red LED)
            Pi->>DB: Log anomaly
        end
    end
    DB-->>Pi: Realtime sync
    DB-->>Note: Teacher console updates live
```

## System architecture

```mermaid
flowchart TB
    subgraph Classroom["Raspberry Pi (classroom door)"]
        PIR["PIR Motion Sensor<br/>HC-SR501 · GPIO4"]
        CAM["Pi Camera 3<br/>IMX708 autofocus"]
        LCD["16x2 I2C LCD<br/>PCF8574 @ 0x27"]
        LED["Green / Red LEDs<br/>GPIO17 / GPIO27"]
        SVC["pi_service.py<br/>scanner + registration"]
        PIR --> SVC
        CAM --> SVC
        SVC --> LCD
        SVC --> LED
    end

    subgraph Cloud["Supabase"]
        DB[("Postgres<br/>students, sessions,<br/>attendance, anomalies")]
        AUTH["Auth"]
        RT["Realtime"]
    end

    subgraph Web["Teacher Console (Netlify / React)"]
        UI["Dashboard, Students,<br/>Sessions, Anomalies"]
    end

    SVC <-->|service-role key| DB
    UI <-->|anon key + login| AUTH
    UI <-->|reads / writes| DB
    DB --> RT --> UI

    MAIL["scheduler.py<br/>emails QR 5 min<br/>before class"]
    DB --> MAIL
    MAIL -.->|SMTP| Student["Student inbox"]
```

## What's in the repo

```
CEN425_FINAL/
├── DEPLOYMENT_GUIDE.md      full setup walkthrough: hardware wiring, Supabase, Netlify, Pi
├── diagrams/
│   └── overview.png         high-level system diagram (used above)
├── PI/                      everything that runs on the Raspberry Pi
│   ├── pi_service.py        the main program — scanner + on-device registration
│   ├── run_service.sh       launcher script (loads .env, activates venv, frees the camera)
│   ├── attendance_scanner.py   scanner-only mode, no registration UI
│   ├── register.py          standalone supervised registration flow
│   ├── build_roster.py      generates the attendance Excel sheet + QR codes
│   ├── scheduler.py         emails each student their QR ~5 min before class starts
│   ├── config.py            all the tunable thresholds, pins, and paths live here
│   ├── crypto_utils.py      HMAC signing/verification for QR payloads
│   ├── qr_generator.py      QR image generation
│   ├── mailer.py            SMTP sending
│   ├── supabase_sync.py     pushes attendance + anomalies to Supabase
│   ├── diagnose.py / test_face.py / debug_view.py   hardware + model sanity checks
│   ├── clear_faces.py / reset_attendance.py / reset_demo.py   reset utilities for re-runs
│   ├── download_models.sh   pulls the YuNet + SFace ONNX models
│   ├── face_detection_yunet_2023mar.onnx
│   ├── face_recognition_sface_2021dec.onnx
│   ├── requirements.txt
│   ├── .env.example
│   ├── CEN425_Attendance.xlsx   local record of attendance
│   └── qrcodes/              generated per-student QR images
├── BACKEND/
│   └── supabase/
│       ├── 01_schema.sql     tables: students, sessions, attendance, anomalies
│       ├── 02_policies.sql   row-level security policies
│       └── 03_seed.sql       demo data — 6 students, 2 sessions
└── FRONTEND/                 React + Vite teacher console
    ├── src/pages/            Dashboard, Students, Sessions, Anomalies, Login
    ├── src/components/       shared UI (modals, badges, cards, sidebar…)
    ├── src/lib/supabase.js   Supabase client setup
    ├── tailwind.config.js
    ├── netlify.toml
    └── .env.example
```

## Hardware

| Part | Pi pin (BCM) | Notes |
|---|---|---|
| PIR motion sensor (HC-SR501) | GPIO4 | wakes the scanner when someone approaches |
| Pi Camera 3 (IMX708) | CSI ribbon | autofocus, used for both QR and face capture |
| 16x2 I2C LCD (PCF8574 backpack) | GPIO2/GPIO3 (I2C) | shows scan prompts and results |
| Green LED | GPIO17 | accepted scan |
| Red LED | GPIO27 | rejected scan / anomaly |

Full wiring diagram and pin table are in `DEPLOYMENT_GUIDE.md`. If you don't have a PIR sensor handy, flip `USE_PIR = False` in `config.py` and it'll fall back to camera-based motion detection instead.

## Tech stack

- **Edge / Pi:** Python, OpenCV (YuNet + SFace via `cv2.FaceDetectorYN` / `cv2.FaceRecognizerSF`), `picamera2`, RPLCD, RPi.GPIO, `qrcode`/`pyzbar`
- **Backend:** Supabase (Postgres + Auth + Realtime), row-level security policies
- **Frontend:** React 18, Vite, Tailwind CSS, `@supabase/supabase-js`, deployed on Netlify
- **Notifications:** SMTP (Gmail) for pre-class QR emails

## Getting it running

The short version — full detail (including the Supabase SQL order and Netlify env vars) is in `DEPLOYMENT_GUIDE.md`:

1. **Supabase** — create a project, run the three SQL files in `BACKEND/supabase/` in order (`01_schema.sql` → `02_policies.sql` → `03_seed.sql`), then create yourself a login user under Authentication.
2. **Frontend** — `cd FRONTEND`, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in `.env.local`, `npm install && npm run build`, deploy `dist/` to Netlify (or connect the repo — `netlify.toml` is already set up).
3. **Raspberry Pi** — `cd PI`, set up a venv, `pip install -r requirements.txt`, run `./download_models.sh` to grab the ONNX models, fill in `.env` with your Supabase **service_role** key (not anon — the Pi needs write access), then `python build_roster.py` followed by `python pi_service.py` (or `run_service.sh`).

## A few implementation notes worth knowing

- The face acceptance threshold (`FACE_ACCEPT_SCORE` in `config.py`) is set to 0.82 rather than a stricter value — testing showed indoor lighting on the Pi Camera 3 tops out around 0.90–0.98 confidence, so a very high threshold ends up rejecting legitimate faces more than it blocks impostors. It's tunable per-deployment.
- Attendance after class start + 15 minutes gets flagged **Late** automatically; this is configurable via `LATE_THRESHOLD_MINUTES`.
- The Excel file (`CEN425_Attendance.xlsx`) is kept as the "paper trail" local record, while Supabase acts as the live, realtime-synced copy the teacher console reads from.
- Anything that fails verification — bad QR signature, no face match, timeout — gets logged as an anomaly rather than silently dropped, so there's an audit trail of every attempted (and failed) scan.

## Authors

- [Ayman Hanoon](https://www.linkedin.com/in/ayman-hanoon/)
- [Abdulrahman Tamim](https://www.linkedin.com/in/abdulrahman-tamim/)

## License

No license file is included — treat this as coursework/academic submission code unless you add one.
