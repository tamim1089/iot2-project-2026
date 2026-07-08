# CEN425 Secure Attendance — Final Deployment Guide

A QR + face-verified attendance system: Raspberry Pi hardware, Supabase data
layer, and a teacher web console on Netlify.

```
  Teacher Console (Netlify, React)
        │  writes commands / reads live data
        ▼
     Supabase  (Postgres + Auth + Realtime)
        ▲  service-role: reads commands, receives events
        │
   Raspberry Pi  ──  pi_service.py  (scanner + registration, one camera)
        │
   PIR sensor → camera → LCD → LEDs
```

---

## 1. Hardware wiring

| Component | Pi pin (BCM) | Physical pin | Notes |
|---|---|---|---|
| Green LED (+ through 330Ω) | GPIO17 | 11 | accepted scan |
| Red LED (+ through 330Ω)   | GPIO27 | 13 | rejected / anomaly |
| I2C LCD — SDA | GPIO2 | 3 | 16x2 with PCF8574 backpack @ 0x27 |
| I2C LCD — SCL | GPIO3 | 5 | |
| I2C LCD — VCC | 5V | 2 or 4 | |
| I2C LCD — GND | GND | 6 | |
| **PIR sensor — OUT** | **GPIO4** | **7** | HC-SR501 motion sensor |
| **PIR sensor — VCC** | **5V** | **2 or 4** | |
| **PIR sensor — GND** | **GND** | **9 / 14 / …** | |
| Pi Camera 3 (IMX708) | CSI ribbon | — | autofocus |

The PIR's OUT line goes HIGH when it sees motion; the software reads it on
GPIO4. The two trim pots on an HC-SR501 set sensitivity and how long OUT
stays HIGH — start both around the middle.

To switch back to camera-based motion (no PIR), set `USE_PIR = False` in
`config.py`.

---

## 2. Supabase (database + auth)

1. Create a project at supabase.com. Save the DB password.
2. **Project Settings → API**, copy: **Project URL**, **anon public** key, and **service_role** secret (click Reveal).
3. **SQL Editor → New query** → run `BACKEND/supabase/01_schema.sql`.
4. New query → run `BACKEND/supabase/02_policies.sql`.
5. New query → run `BACKEND/supabase/03_seed.sql` (loads the 6 students + 2 sessions).
6. **Authentication → Users → Add user** → set email + password, tick **Auto Confirm**. (Dummy creds are fine — this is just your console login.)

---

## 3. Netlify (teacher console)

```bash
cd FRONTEND
cat > .env.local << 'ENV'
VITE_SUPABASE_URL=https://YOUR-PROJECT.supabase.co
VITE_SUPABASE_ANON_KEY=your-anon-public-key
ENV
npm install
npm run build
```

Then app.netlify.com → **Add new site → Deploy manually** → drag the
`FRONTEND/dist` folder. Or connect the Git repo (the included `netlify.toml`
sets base `FRONTEND`, build `npm run build`, publish `dist`); add the same two
`VITE_…` vars in **Site settings → Environment**.

Open the URL, sign in with the user from step 2.6.

---

## 4. Raspberry Pi

```bash
cd ~/cen425_attendance

# python deps (first time only)
python -m venv ~/venvs/attendance        # if not already made
source ~/venvs/attendance/bin/activate
pip install -r requirements.txt
./download_models.sh                      # YuNet + SFace models

# credentials — use the SERVICE_ROLE key, not anon
cp PI/.env.example .env
micro .env                                # fill SUPABASE_URL + SUPABASE_SERVICE_KEY
```

Verify the key is the service role (must print service_role):
```bash
set -a; source .env; set +a
echo "$SUPABASE_SERVICE_KEY" | cut -d. -f2 | base64 -d 2>/dev/null | grep -o '"role":"[^"]*"'
```

Build the roster + QR codes, then run the unified service:
```bash
python build_roster.py        # makes CEN425_Attendance.xlsx + qrcodes/
./run_service.sh              # scanner + UI registration, one camera
```

At startup you must see:
```
Using hardware PIR on GPIO4
✓ Supabase enabled
✓ UI commands enabled
```

---

## 5. Demo flow (everything from the browser)

1. Console → **Students** → click the **scan-face icon** on a student → badge shows **Registering…**.
2. Pi LCD shows `Register: <name>` → student stands at the camera → 5 samples captured → badge flips to **Registered** live.
3. Repeat for each student.
4. Someone walks up → **PIR fires** → LCD `Scan your QR / then your face` → they scan QR, then show face → marked present; **Dashboard** updates live.
5. After class-start + 15 min, a scan is tagged **Late** (ArrivalStatus column + dashboard badge).
6. Piggyback / impostor attempts appear under **Anomalies** in real time.
7. QR codes auto-email 5 min before class if `scheduler.py` is running.

---

## 6. Optional: scheduler + always-on services

Auto-email QRs 5 min before class (separate terminal):
```bash
set -a; source .env; set +a
python scheduler.py
```

To survive reboots, make `pi_service.py` a systemd service (`cen425.service`):
```ini
[Unit]
Description=CEN425 attendance service
After=network-online.target
[Service]
User=hex
WorkingDirectory=/home/hex/cen425_attendance
EnvironmentFile=/home/hex/cen425_attendance/.env
ExecStart=/home/hex/venvs/attendance/bin/python pi_service.py
Restart=on-failure
[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now cen425
```

---

## 7. The Excel requirement

The local `CEN425_Attendance.xlsx` is still the primary on-Pi record. The
scanner reads it for the roster and writes `Attendance`, `ArrivalStatus`, and
`ScanTime` on every scan. Supabase is an additional cloud mirror for the live
console; if you leave the Supabase vars blank, the system runs purely on the
Excel.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `UI commands off` at startup | service_role key missing/blank in `.env` (re-source it) |
| Key check prints `anon` | you copied the anon key; use the service_role secret |
| Badge stuck on "Registering…" | `pi_service.py` not running, or wrong key |
| PIR never triggers | check OUT→GPIO4 wiring; raise sensitivity pot; `USE_PIR=True` |
| PIR triggers constantly | lower sensitivity pot; keep it away from heat sources |
| `ModuleNotFoundError` | you're not in the venv — `source ~/venvs/attendance/bin/activate` |
| Console shows "Demo data" | Netlify env vars not set; add VITE_… and redeploy |

## Security notes
- **anon** key is public (frontend). **service_role** key is secret (Pi only).
- Face data never leaves the Pi — only 128-D math templates as local `.npy` files.
