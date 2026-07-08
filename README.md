# CEN425 Secure Attendance System

A university attendance system that actually tries to stop buddy-punching. Students scan a personal QR code and then look into a camera for face verification — both have to match before attendance is logged. Built around a Raspberry Pi at the classroom door, Supabase as the live database, and a small React console the teacher can check from a phone or laptop.

This was built as the final submission for CEN425. It's a working system, not a toy demo — it's meant to actually run in a classroom on real hardware. This README goes deeper than usual on the *why* behind each technical choice, partly so it's useful to future students picking this project apart or building on it.

## Overview

![System overview](diagrams/overview.png)

## Why two-factor attendance

QR-only attendance is trivial to cheat — anyone can screenshot a friend's code and text it to them. Face-only systems struggle with lighting, angle, and false positives in a crowded doorway. So this project pairs both: the QR code proves *identity claim*, the face scan proves *the person behind the claim is actually present*. A student can't sign in for a friend unless they also show up wearing their friend's face.

Under the hood:

- QR payloads are HMAC-SHA256 signed (studentID + sessionID + secret), so they can't be forged or replayed for a different session.
- Face detection runs on **YuNet**, face verification on **SFace** (128-D embeddings, cosine similarity ≥ 0.38 counts as a match).
- Registration is supervised — a teacher or admin has to be the one who binds a face to a student ID. The scanner itself never registers new faces, it only ever checks them against what's already on file.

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

### Dashboard
<img width="1919" height="937" alt="image" src="https://github.com/user-attachments/assets/35b04483-8e90-4ce2-8e20-1c88ef1aedfc" />


## Getting it running

The short version — full detail (including the Supabase SQL order and Netlify env vars) is in `DEPLOYMENT_GUIDE.md`:

1. **Supabase** — create a project, run the three SQL files in `BACKEND/supabase/` in order (`01_schema.sql` → `02_policies.sql` → `03_seed.sql`), then create yourself a login user under Authentication.
2. **Frontend** — `cd FRONTEND`, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in `.env.local`, `npm install && npm run build`, deploy `dist/` to Netlify (or connect the repo — `netlify.toml` is already set up).
3. **Raspberry Pi** — `cd PI`, set up a venv, `pip install -r requirements.txt`, run `./download_models.sh` to grab the ONNX models, fill in `.env` with your Supabase **service_role** key (not anon — the Pi needs write access), then `python build_roster.py` followed by `python pi_service.py` (or `run_service.sh`).

## Technical deep dive

This section explains *how* each piece works, not just that it's there — useful if you're extending this project or studying it for a course.

### 1. Face detection — YuNet

YuNet is a small convolutional face detector (roughly 75k parameters) built for real-time use on low-power hardware like a Raspberry Pi, trained on the WIDER FACE dataset. Instead of the classic Viola-Jones Haar cascade approach (which struggles with side angles, occlusion, and varied lighting), YuNet is a modern CNN detector that OpenCV ships pre-converted to ONNX and exposes through `cv2.FaceDetectorYN`. It outputs a bounding box, five facial landmarks, and a confidence score per detected face — this project only keeps faces above `FACE_ACCEPT_SCORE` (tuned to 0.82 for this camera and lighting setup, see the notes below).

### 2. Face verification — SFace

Once a face is detected, SFace turns the cropped face into a 128-dimensional embedding vector — a compact numeric "fingerprint" of that face. Two embeddings from the same person end up close together in that 128-D space; embeddings from different people end up far apart. SFace was trained with a loss function called *sigmoid-constrained hypersphere loss*, which (unlike earlier approaches like ArcFace's additive angular margin loss) tries not to over-punish low-quality training images, making it more robust on messy, real-world data — which matters a lot for a classroom camera rather than a studio photo.

Comparing two embeddings uses **cosine similarity** — essentially, the angle between the two vectors rather than the distance between them. A cosine similarity of 1.0 means identical direction (same identity), and this project's threshold of 0.38 was chosen because it sits close to the commonly cited LFW (Labeled Faces in the Wild) standard deviation reference point, balancing false accepts against false rejects.

### 3. Why HMAC instead of just an ID or a plain signed URL

Each QR code encodes something like `studentID + sessionID`, then an HMAC-SHA256 of that payload keyed with a server-side secret (`ATTENDANCE_SECRET`). HMAC (Hash-based Message Authentication Code) guarantees two things at once: that the payload hasn't been tampered with, and that whoever generated it knew the secret key. Without the secret, a student can't forge a QR for a session they're not enrolled in, or edit an existing one to claim a different identity — any change to the payload changes the hash completely (the avalanche effect), and the verifier immediately rejects it.

### 4. The two-step scan flow

QR-then-face (rather than doing both at once) exists because a single camera frame trying to read a QR code *and* recognize a face at the same time fights over focus and framing — QR codes want a close, sharp, well-lit shot; faces want a slightly pulled-back framing. Splitting it into two steps (with a `FACE_WAIT_S` timeout window) lets the same camera do both jobs well, one after another.

### 5. Motion sensing — why PIR over always-on camera polling

Constantly running face detection on every camera frame burns CPU and power for no reason when nobody's at the door. The HC-SR501 PIR (Passive InfraRed) sensor detects the infrared heat signature of a moving body and only wakes the Pi's detection loop when someone actually approaches — a classic "sleep until interrupt" pattern applied to physical hardware instead of software. As a fallback for setups without a PIR sensor, the system can use frame-differencing based motion detection directly on the camera feed instead (`USE_PIR = False`).

### 6. Database security — Postgres Row Level Security (RLS)

Rather than trusting the frontend to only ask for "safe" data, every table in Supabase (which is Postgres underneath) has row-level security policies that are enforced by the database itself — not the application code. This means even if a bug in the React app tried to query every student's data at once, Postgres would silently filter the result down to what that specific authenticated role is allowed to see. The Raspberry Pi uses the privileged `service_role` key (which bypasses RLS, since it needs full write access to log attendance), while the teacher console uses the restricted `anon` key plus a logged-in session, governed entirely by the policies in `02_policies.sql`.

### 7. Why Excel *and* Supabase

Supabase is the live, realtime-synced source of truth that the teacher console reads from. But local Excel export (`CEN425_Attendance.xlsx`, built with `openpyxl`) is kept in parallel as a portable, offline-readable audit record that doesn't depend on the internet connection or a third-party service being up — useful for something like an end-of-semester compliance record.

## A few implementation notes worth knowing

- The face acceptance threshold (`FACE_ACCEPT_SCORE` in `config.py`) is set to 0.82 rather than a stricter value — testing showed indoor lighting on the Pi Camera 3 tops out around 0.90–0.98 confidence, so a very high threshold ends up rejecting legitimate faces more than it blocks impostors. It's tunable per-deployment.
- Attendance after class start + 15 minutes gets flagged **Late** automatically; this is configurable via `LATE_THRESHOLD_MINUTES`.
- The Excel file (`CEN425_Attendance.xlsx`) is kept as the "paper trail" local record, while Supabase acts as the live, realtime-synced copy the teacher console reads from.
- Anything that fails verification — bad QR signature, no face match, timeout — gets logged as an anomaly rather than silently dropped, so there's an audit trail of every attempted (and failed) scan.
- **A privacy note worth flagging explicitly**: facial embeddings are biometric data. Under GDPR (Article 9) and similar frameworks, biometric data used for unique identification is a "special category" requiring an explicit legal basis (typically informed consent) — something worth designing for from day one in any real deployment of a system like this, not bolted on afterward.

## Authors

- [Ayman Hanoon](https://www.linkedin.com/in/ayman-hanoon/)
- [Abdulrahman Tamim](https://www.linkedin.com/in/abdulrahman-tamim/)
- Ali Aldhaheri

## References & further reading

Grouped by topic, for anyone who wants to go deeper on any single piece of this system.

**Face detection & recognition (research)**
1. [YuNet model, weights, and benchmark results (OpenCV Zoo)](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
2. [libfacedetection — the original YuNet author's repository](https://github.com/ShiqiYu/libfacedetection)
3. [YuNet model card (Hugging Face)](https://huggingface.co/opencv/face_detection_yunet)
4. [OpenCV blog: YuNet vs Haar Cascade Classifier comparison](https://opencv.org/blog/opencv-face-detection-cascade-classifier-vs-yunet/)
5. [OpenCV tutorial: DNN-based Face Detection and Recognition](https://docs.opencv.org/4.13.0/d0/dd4/tutorial_dnn_face.html)
6. [LearnOpenCV: real-time face blur/pixelation with YuNet](https://learnopencv.com/face-blur-pixelation-opencv-yunet/)
7. [SFace paper — "Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition" (arXiv)](https://arxiv.org/abs/2205.12010)
8. [SFace official code release](https://github.com/zhongyy/SFace)
9. [ArcFace paper — "Additive Angular Margin Loss for Deep Face Recognition" (arXiv)](https://arxiv.org/abs/1801.07698)
10. [ArcFace CVPR 2019 paper page (CVF Open Access)](https://openaccess.thecvf.com/content_CVPR_2019/html/Deng_ArcFace_Additive_Angular_Margin_Loss_for_Deep_Face_Recognition_CVPR_2019_paper.html)
11. [InsightFace's own explainer on ArcFace](https://www.insightface.ai/research/arcface)
12. [WIDER FACE paper — the dataset YuNet is trained/benchmarked on (arXiv)](https://arxiv.org/abs/1511.06523)
13. [WIDER FACE dataset homepage](http://shuoyang1213.me/WIDERFACE/)
14. [Labeled Faces in the Wild (LFW) dataset homepage](http://vis-www.cs.umass.edu/lfw/)
15. [Face anti-spoofing / liveness detection survey (arXiv)](https://arxiv.org/abs/2106.14948)
16. [Cosine similarity — background reading](https://en.wikipedia.org/wiki/Cosine_similarity)

**Cryptography & QR codes**
17. [RFC 2104 — HMAC: Keyed-Hashing for Message Authentication](https://www.rfc-editor.org/rfc/rfc2104.html)
18. [Python `hmac` module documentation](https://docs.python.org/3/library/hmac.html)
19. [`qrcode` Python library (PyPI)](https://pypi.org/project/qrcode/)
20. [`pyzbar` Python library (PyPI)](https://pypi.org/project/pyzbar/)
21. [pyzbar usage walkthrough (note.nkmk.me)](https://note.nkmk.me/en/python-pyzbar-barcode-qrcode/)
22. [PyImageSearch: OpenCV + ZBar barcode/QR scanner tutorial (incl. Raspberry Pi deployment)](https://pyimagesearch.com/2018/05/21/an-opencv-barcode-and-qr-code-scanner-with-zbar/)
23. [peppe8o: reading QR codes on a Raspberry Pi with pyzbar](https://peppe8o.com/read-qr-codes-from-raspberry-pi-with-pyzbar-and-python/)
24. [NIST SP 800-63B — Digital Identity Guidelines (covers QR-based out-of-band authenticator transfer)](https://pages.nist.gov/800-63-4/sp800-63b.html)

**Hardware**
25. [HC-SR501 PIR sensor datasheet, specs, and pinout](https://components101.com/sensors/hc-sr501-pir-sensor)
26. [SunFounder: PIR Motion Module lesson for Raspberry Pi](https://docs.sunfounder.com/projects/umsk/en/latest/05_raspberry_pi/pi_lesson12_pir_motion.html)
27. [Newbiely: interfacing the HC-SR501 with Raspberry Pi](https://newbiely.com/tutorials/raspberry-pi/raspberry-pi-motion-sensor)
28. [peppe8o: HC-SR501 motion detection wiring and Python code](https://peppe8o.com/raspberry-pi-pir-hc-sr501-motion-detection/)
29. [RPLCD documentation — getting started with I2C character LCDs](https://rplcd.readthedocs.io/en/stable/getting_started.html)
30. [RPLCD GitHub repository](https://github.com/dbrgn/RPLCD)
31. [Picamera2 GitHub repository](https://github.com/raspberrypi/picamera2)
32. [Picamera2 project homepage / docs](https://picamera2.com/)
33. [gpiozero documentation](https://gpiozero.readthedocs.io/en/stable/)
34. [smbus2 (I2C library used by RPLCD) on PyPI](https://pypi.org/project/smbus2/)
35. [systemd.service manual — useful if you turn pi_service.py into a boot-time daemon](https://www.freedesktop.org/software/systemd/man/systemd.service.html)

**Backend / database**
36. [Supabase docs — Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
37. [PostgreSQL official docs — Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
38. [PostgreSQL official docs — CREATE POLICY reference](https://www.postgresql.org/docs/current/sql-createpolicy.html)
39. [Supabase docs — RLS troubleshooting / simplified explainer](https://supabase.com/docs/guides/troubleshooting/rls-simplified-BJTcS8)
40. ["Mastering Supabase RLS as a Beginner" — community walkthrough](https://dev.to/asheeshh/mastering-supabase-rls-row-level-security-as-a-beginner-5175)
41. [Supabase RLS production patterns / best practices (MakerKit)](https://makerkit.dev/blog/tutorials/supabase-rls-best-practices)
42. [openpyxl documentation — reading/writing the Excel attendance record](https://openpyxl.readthedocs.io/en/stable/)

**Frontend & deployment**
43. [React documentation](https://react.dev/)
44. [Vite guide](https://vitejs.dev/guide/)
45. [Tailwind CSS documentation](https://tailwindcss.com/docs)
46. [Tailwind CSS — installing with Vite](https://tailwindcss.com/docs/installation/using-vite)
47. [Netlify docs — deploying a Vite app](https://docs.netlify.com/build/frameworks/framework-setup-guides/vite/)
48. [Netlify documentation homepage](https://docs.netlify.com/)

**Privacy, standards & ethics of biometric systems**
49. [GDPR Article 9 — full text (processing of special categories of personal data)](https://gdpr-info.eu/art-9-gdpr/)
50. [GDPR Article 9 — annotated version with recitals and case law](https://gdpr-text.com/read/article-9/)
51. [ICO (UK) — What is special category (biometric) data?](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/special-category-data/what-is-special-category-data/)
52. [NIST SP 800-63 FAQ — biometric False Match Rate requirements for authentication](https://pages.nist.gov/800-63-FAQ/)

## License

MIT — see [LICENSE](LICENSE) for details.
