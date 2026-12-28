---
trigger: glob
globs: "**/backend/**"
description: Rules for backend/ (Python 3.11, uv, FastAPI, OpenCV, YOLO11n + ByteTrack, stairs-detection-omdhg, Piper TTS, EasyOCR, SQLite)
---

# Backend Rules (`backend/`)

Folder-scoped rules for the offline Python backend. Inherit global bans, pitch framing, and phase gates from root [AGENTS.md](../../AGENTS.md). Follow [backend-plan.md](../../agent-docs/backend-plan.md) for architecture and phase steps.

## Stack & Verified Environment

- **Runtime:** Python `3.11.18` in `backend/.venv`, managed with **`uv`** (do not use system Python 3.15).
- **Hardware:** CPU-only Intel Core i5-7300U (2C / 4T), **7.4 GB RAM**, Intel HD Graphics 620, `HP HD Camera`.
- **Installed & verified:**
  - Base / Phase 1 (PASSED): `fastapi==0.169.1`, `uvicorn[standard]==0.58.0`, `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`, `opencv-python==5.1.0.95`, `ultralytics==8.4.264`, `lap==0.5.14`; local `backend/models/yolo11n.pt` (`5.4 MB`). Baseline: ~`9.4–15.8 FPS` (`13.93 FPS` avg) at `imgsz=320`, `frame_skip=2`.
  - Phase 2 (IMPLEMENTED — awaiting speaker sign-off): `piper-tts==1.9.2`, `onnxruntime==1.32.0`; local `backend/models/en_US-lessac-medium.onnx` (`63.2 MB`) + `.onnx.json` (`768 ms` CPU synth for `2.0 s` WAV; stdlib `winsound.SND_MEMORY` playback).
- **Pending by phase:** install only when each phase starts — Phase 3 (stairs weights in `backend/models/`), Phase 4 (`easyocr`), Phase 5 (stdlib `sqlite3`; **DB is not initialized yet**).

## Commands (Verified)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# If using auto-reload, ALWAYS restrict to app/ so WatchFiles ignores .venv/:
# .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
.\.venv\Scripts\python.exe tests\test_phase2.py
uv pip install --python .\.venv\Scripts\python.exe <package>
# Always install PyTorch CPU wheels via:
# uv pip install --python .\.venv\Scripts\python.exe --index-url https://download.pytorch.org/whl/cpu torch torchvision
```

## Key Paths

- `backend/app/main.py` — FastAPI lifespan (`models.obstacle`, `models.tts`), localhost CORS, `GET /api/health`, `POST /api/session/start`, `POST /api/session/stop`, `WS /ws/live`
- `backend/app/config.py` — Paths, `imgsz=320`, `frame_skip=2`, `CORRIDOR_MARGIN=0.25`, `AHEAD_RATIO=0.30`, `CLOSE_RATIO=0.55`, `CONFIRM_TICKS=2`, `CLOSE_COOLDOWN_SEC=2.5`, `AHEAD_COOLDOWN_SEC=5.0`, `GLOBAL_GAP_SEC=1.0`, `OBSTACLE_CLASSES`
- `backend/app/state.py` — Thread-safe in-memory runtime state (no SQLite yet)
- `backend/app/camera.py` — Background OpenCV capture thread (latest-frame slot, `CAP_DSHOW` + fallback)
- `backend/app/detector.py` — Local-only `yolo11n.pt` + ByteTrack (`bytetrack.yaml`, in-memory `track_id` only), dashed 25%/75% corridor lines + zone-colored boxes
- `backend/app/zones.py` — Central 50% corridor + 25% overlap check, `quiet`/`ahead`/`close`, `"slightly left"` / center / `"slightly right"` phrases
- `backend/app/cooldown.py` — 2-tick flicker filter, priority (`stairs` > `close` > `ahead`), per-`(source, label)` cooldown (`2.5 s` / `5.0 s`), `1.0 s` global gap, immediate `ahead` → `close` escalation
- `backend/app/tts.py` — Non-blocking `piper_tts.PiperVoice` daemon worker (`winsound.SND_MEMORY`, single overwriteable priority slot, `flush()` on Stop, zero temp `.wav` files)
- `backend/app/ws.py` — `/ws/live` `ConnectionManager` + JPEG base64 encoder
- `backend/tests/test_phase2.py` — Unit tests for `zones.py`, `cooldown.py`, and missing-voice TTS handling
- `backend/requirements.txt` — Pinned tested versions
- `backend/models/` — Gitignored weights (`yolo11n.pt`, `en_US-lessac-medium.onnx` + `.onnx.json`, future stairs weights)
- `backend/test_videos/` — Gitignored backup stairs clip for Phase 3 testing

## Locked-In Model & Tracking Plan

- **Obstacles (Phase 1+):** `yolo11n.pt` (COCO — no `door` class) + **ByteTrack** (`bytetrack.yaml`). Keep `track_id` strictly **in memory**.
- **Stairs (Phase 3+):** Fine-tune **`yolo11n`** (detection, **not** `-seg`) off-laptop on Kaggle/Colab using **`stairs-detection-omdhg`** (Roboflow, 5,914 imgs, single class `stairs`, CC BY 4.0) with brightness/contrast/HSV-value jitter for dark indoor tiles and backlighting. Save weights to `backend/models/`.

## Strict Backend Rules

- **DRY & KISS:** Small single-purpose modules in `backend/app/`; create each module only in its phase.
- **Contracts first:** Follow [api-contract.md](../../agent-docs/api-contract.md), [db-schema.md](../../agent-docs/db-schema.md), and [backend-plan.md](../../agent-docs/backend-plan.md); update docs before changing routes, WS events, or columns.
- **Decoupled threads:** Camera capture (single latest-frame slot), inference loop, and Piper TTS worker must never block each other.
- **CPU / RAM budget:** Default `imgsz=320`, configurable `frame_skip`, lazy-load EasyOCR strictly on Read Mode, throttle `/ws/live` preview frames (~8–10 FPS max).
- **Offline & local-only:** Bind `127.0.0.1`, localhost CORS (`allow_credentials=False`), zero external calls at runtime.
- **DB hygiene:** SQLite WAL + `foreign_keys=ON`; allowed tables only (`settings`, `sessions`, `event_logs` for spoken alerts only, `ocr_history`). **No** raw frames, BLOBs, quiet detections, `track_id` histories, bboxes, steps, or movement trajectories.
- **Docs check:** Use Context7 before writing new library API code (`cv2`, `ultralytics`, `easyocr`, `piper-tts`, etc.).
- **Never commit:** `backend/.venv/`, `backend/models/`, `backend/test_videos/`, `*.pt`, `*.onnx`, `*.wav`, `*.db`.
