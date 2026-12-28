# Phase 1 — Backend Core (`phase-1-core.md`)

**Goal:** Run the local FastAPI backend with live `HP HD Camera` capture (OpenCV), **`yolo11n.pt`** COCO obstacle detection + **ByteTrack** tracking (in memory only), and throttled annotated preview frames pushed over WebSocket `/ws/live`.

Follow global bans in [AGENTS.md](../../AGENTS.md), backend guardrails in [.agents/rules/backend.md](../../.agents/rules/backend.md), architecture in [backend-plan.md](../backend-plan.md), and exact JSON shapes in [api-contract.md](../api-contract.md).

---

## 1. Dependencies to Install (`uv`, Python 3.11)

```powershell
cd backend
uv pip install --python .\.venv\Scripts\python.exe opencv-python ultralytics lap
```

Pin the exact installed versions into `backend/requirements.txt` (do **not** install `piper-tts`, `easyocr`, or `onnxruntime` yet).

Download/cache `yolo11n.pt` into `backend/models/` (gitignored) so runtime stays **100% offline** after setup. Note: standard COCO has **no `door` class**.

---

## 2. Allowed Files (Create / Modify)

- `backend/requirements.txt` — pin `opencv-python`, `ultralytics`, `lap` (+ `pytest` only if kept out or separate dev check)
- `backend/app/config.py` — paths (`models/`), default `imgsz=320`, `frame_skip=2`, `conf_threshold=0.45`, preview FPS cap (`8–10`), obstacle COCO class allow-list
- `backend/app/state.py` — thread-safe app state (`running`, `mode`, `camera_source`, `session_id`, `fps`, model loaded flags, latest error)
- `backend/app/camera.py` — OpenCV background capture thread (`cv2.VideoCapture(0)`) overwriting a single latest-frame slot; clean start/release on stop
- `backend/app/detector.py` — `yolo11n.pt` + ByteTrack (`tracker="bytetrack.yaml"`, `persist=True`) CPU wrapper; returns detections (`label`, `confidence`, `bbox`, in-memory `track_id`) and draws preview boxes
- `backend/app/ws.py` — `/ws/live` connection manager broadcasting `status` and throttled `frame` JSON messages
- `backend/app/main.py` — wire lifespan cleanup, `GET /api/health`, `POST /api/session/start` (`source="webcam"` only), `POST /api/session/stop`, and `WS /ws/live`

*(Optional lightweight verification script/test under `backend/tests/test_phase1.py` if needed.)*

---

## 3. Hard Bans (Out of Scope for Phase 1)

- **No** Piper TTS / audio output / cooldown / `zones.py` (Phase 2)
- **No** stairs model (`stairs.py`) or `video_file` camera input (Phase 3)
- **No** EasyOCR or Read Mode (`POST /api/mode`, `POST /api/ocr/read`) (Phase 4)
- **No** SQLite DB (`db.py`), settings persistence, or history routes (Phase 5)
- **No** `frontend/` changes (Phase 5)
- **No** storing frames, bboxes, coordinates, or `track_id` histories anywhere on disk
- **No** cloud/online runtime calls after `yolo11n.pt` is saved locally

---

## 4. Implementation Rules (DRY / KISS)

- Capture thread must **never** queue old frames — overwrite one latest frame protected by a lock.
- Inference runs on CPU every `frame_skip` frames at `imgsz=320` and never blocks FastAPI's event loop.
- Map `mode` / `source` / `status` / `frame` payloads strictly to [api-contract.md](../api-contract.md) (leave `zone` as `"quiet"` or omitted only if contract allows — use `"quiet"` in Phase 1 since zone rules arrive in Phase 2).
- On `POST /api/session/stop` or server shutdown, stop the worker cleanly and call `cap.release()`.
- Return `409` if starting while already running or stopping when idle; return `503` if `HP HD Camera` fails to open.

---

## 5. Real-World Pass Test (Gate to Phase 2)

1. Turn off Wi-Fi (confirm `yolo11n.pt` loads locally from `backend/models/` with zero network access).
2. Start server:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Check `GET /api/health` → `status: "ok"`, `running: false`, `models.obstacle: true`.
4. Call `POST /api/session/start` with `{"source": "webcam"}` → `HP HD Camera` LED turns on, `running: true`, `mode: "walk"`.
5. Connect a local WebSocket client to `ws://127.0.0.1:8000/ws/live` and hold a person / chair / bottle in view:
   - Receive `status` on connect and throttled `frame` messages with `jpeg_b64`, `fps`, and `detections`.
   - Confirm in-memory ByteTrack `track_id` stays stable across consecutive frames for a stationary object.
   - Record measured average **CPU FPS** on the i5-7300U.
6. Call `POST /api/session/stop` → camera LED turns off cleanly, `running: false`, `mode: "idle"`.
7. Repeat Start → Stop once more to verify clean camera reopen with no lock/hang.

---

## 6. Handoff Summary (Fill After Pass Test — 3–5 Lines)

- **Built:** `config.py`, `state.py`, `camera.py`, `detector.py`, `ws.py`, `main.py` (`GET /api/health`, `POST /api/session/start`, `POST /api/session/stop`, `WS /ws/live`).
- **Versions / Model:** `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`, `opencv-python==5.1.0.95`, `ultralytics==8.4.264`, `lap==0.5.14`; local weights at `backend/models/yolo11n.pt` (`5,613,764` bytes).
- **Measured CPU FPS:** `13.93 FPS` average (`15.4 FPS` latest) at `imgsz=320`, `frame_skip=2` on i5-7300U CPU (detected `person` at `0.899` confidence; `32` WS frames in `6s`; `Start → Stop → Start → Stop` passed cleanly).
- **Known issues / tuning notes:** None observed. ByteTrack `track_id` is overlaid on preview frames (`#id`) and kept in memory only; user tested live webcam and confirmed `bed` and `chair` detection working cleanly.
- **Ready for Phase 2:** Yes (Phase 1 passed).
