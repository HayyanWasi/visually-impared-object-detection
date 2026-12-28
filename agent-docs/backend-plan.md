# Backend Plan (`backend-plan.md`)

Offline Python backend roadmap for the visually impaired assistive web app.
Single source of truth for **endpoints/events** stays in [api-contract.md](api-contract.md); **tables/columns** stay in [db-schema.md](db-schema.md); **rules/bans** stay in [AGENTS.md](../AGENTS.md) and [.agents/rules/backend.md](../.agents/rules/backend.md). Do not duplicate them here (**DRY / KISS**).

---

## 1. Runtime Architecture (CPU-Only Laptop)

Target machine: Intel Core i5-7300U (2C / 4T), **7.4 GB RAM**, Intel HD Graphics 620 (no CUDA), `HP HD Camera`.

```mermaid
flowchart LR
    Cam["HP HD Camera\n(or video_file in Phase 3)"] --> Cap["Capture Thread\n(latest-frame slot)"]
    Cap --> Loop["Inference Loop\n(frame_skip, imgsz=320)"]
    Loop -->|walk| Obs["YOLO11n COCO\n+ ByteTrack (in-memory)"]
    Loop -->|walk| Stairs["YOLO11n Stairs\n(Phase 3, backend/models/)"]
    Loop -->|read| OCR["Sharp-Frame Selector\n+ Lazy EasyOCR (Phase 4)"]
    Obs --> Zones["Zone & Corridor Rules\n(quiet / ahead / close)"]
    Stairs --> Zones
    Zones --> CD["Priority & Cooldown\n(2-3 s anti-spam)"]
    CD --> TTS["Piper TTS Worker\n(daemon thread)"]
    OCR --> TTS
    TTS --> Spk["Laptop Speakers"]
    CD --> DB[("SQLite WAL\n(Phase 5)")]
    OCR --> DB
    Loop --> WS["FastAPI + /ws/live\n(preview ~8-10 FPS max)"]
    DB --> WS
```

**Why 3 decoupled paths:**
1. **Capture thread:** Overwrites a single latest-frame slot (no unbounded queue = zero lag buildup).
2. **Inference loop:** Runs on CPU every `frame_skip` frames at `imgsz=320` (configurable). Never blocks capture or speech.
3. **Piper TTS worker:** Background daemon thread drains a small priority queue (`stairs` > `close` > `ahead`), drops stale queued obstacle phrases, and flushes immediately on `Stop` or `Read Mode`.

---

## 2. Planned Module Layout (`backend/app/`)

Create each module **only in its phase** (no empty stubs ahead of time):

| File | Phase | Responsibility |
| :--- | :---: | :--- |
| `main.py` | Base (done) | FastAPI app, localhost CORS, `GET /api/health`; later registers routes & WS |
| `config.py` | 1 | Paths (`models/`, `test_videos/`, `app_data.db`), default runtime settings |
| `state.py` | 1 | Thread-safe app state (`running`, `mode`, `source`, latest FPS, active session) |
| `camera.py` | 1 (3 adds video) | OpenCV capture thread (`cv2.VideoCapture(0)`; Phase 3 adds looping `.mp4` from `test_videos/`) |
| `detector.py` | 1 | `yolo11n` COCO obstacle detection + **ByteTrack** (`bytetrack.yaml`, `track_id` in memory only) |
| `ws.py` | 1 | WebSocket `/ws/live` connection manager + throttled frame/status/alert/ocr broadcast |
| `zones.py` | 2 | Center-corridor filter + normalized bbox height/bottom-edge → `quiet` / `ahead` / `close` |
| `cooldown.py` | 2 | Priority arbitration (`stairs` > `close` > `ahead`), 2–3 s anti-spam, `ahead` → `close` escalation |
| `tts.py` | 2 | Non-blocking Piper TTS offline `.onnx` worker → laptop speaker playback |
| `stairs.py` | 3 | Lightweight `yolo11n` stairs detector wrapper (loads from `backend/models/`; degrades cleanly if absent) |
| `ocr.py` | 4 | Laplacian-variance sharp-frame picker + lazy-loaded CPU EasyOCR (`gpu=False`) |
| `db.py` | 5 | SQLite WAL init, pragmas, CRUD for the 4 allowed tables only |

---

## 3. Detection & Tracking Plan

### 3.1 Obstacles + ByteTrack (Phase 1)
- Model: pretrained **`yolo11n.pt`** (COCO 80 classes — note **no `door` class**).
- Default obstacle subset: large walking hazards (e.g., `person`, `chair`, `bench`, `couch`, `dining table`, `bed`, `potted plant`, `suitcase`, etc. — tune during Phase 1 physical test).
- Tracker: **`ultralytics` built-in ByteTrack** (`tracker="bytetrack.yaml"`, `persist=True`) so detections stay stable across skipped frames and support `ahead` → `close` escalation.
- Strict boundary: `track_id` stays strictly **in memory**. **Never** write `track_id`, bboxes, coordinates, steps, or movement trajectories to SQLite.

### 3.2 Stairs Model — Off-Laptop Training (`stairs-detection-omdhg`)
- **Dataset:** [`stairs-detection-omdhg`](https://universe.roboflow.com/stairs-detection-6bozl/stairs-detection-omdhg) (Roboflow Universe, **5,914** images, 640×640, single class **`stairs`**, CC BY 4.0, YOLOv11 export format).
- **Training location:** Kaggle or Colab GPU (**training only** — never runtime).
- **Model:** Fine-tune **`yolo11n.pt`** (object detection, **not** `-seg`).
- **Required augmentations for indoor target stairs** (dark matte tiles, low tread/riser contrast, harsh window backlighting):
  - Brightness / contrast / HSV-value jitter (`hsv_v`)
  - Moderate blur & random shadow simulation
  - Mild scale/translation (avoid vertical flips!)
- **Honest evaluation:** Hold out the real stairs demo clip (`backend/test_videos/`, 15–20 s) and test frames completely from training so reported metrics are real.
- **Deployment artifact:** Place trained `best.pt` (and optionally exported `best.onnx` if CPU FPS improves) in `backend/models/` (gitignored).
- **Scope note:** Presence warning only (`"Stairs ahead"` / `"Stairs close"`). Does **not** guide individual steps; note flat-webcam limits for downward drop-offs in the final report.

---

## 4. Phase-by-Phase Execution & Pass Tests

Do not advance until the current phase passes a physical test on the laptop.

### Phase 1 — Backend Core
- **Install (`uv`):** `opencv-python`, `ultralytics`, `lap` (pin tested versions in `backend/requirements.txt`).
- **Build:** `config.py`, `state.py`, `camera.py` (webcam only), `detector.py` (`yolo11n` + ByteTrack), `ws.py`, wire `POST /api/session/start`, `POST /api/session/stop`, `GET /api/health`, `/ws/live`.
- **Pass test:** `HP HD Camera` opens cleanly; `yolo11n` + ByteTrack reports detections with stable in-memory track IDs and measured CPU FPS; `Stop` releases the camera cleanly.

### Phase 2 — Audio & Anti-Spam
- **Install / download:** Piper TTS offline runtime + `.onnx` + `.onnx.json` voice model into `backend/models/`.
- **Build:** `zones.py`, `cooldown.py`, `tts.py`; wire `alert` WS events on spoken alerts only.
- **Pass test:** Move a chair/person toward the webcam → hear distinct `"ahead"` vs `"close"` alerts from laptop speakers with **no** repetition inside the 2–3 s cooldown, and immediate escalation when moving `ahead` → `close`.

### Phase 3 — Stairs Warning
- **Prep:** Train `yolo11n` on `stairs-detection-omdhg` in Kaggle/Colab, download weights to `backend/models/`, place 15–20 s real stairs clip in `backend/test_videos/`.
- **Build:** `stairs.py`, `video_file` source support in `camera.py`, `GET /api/videos`.
- **Pass test:** Test against the backup stairs clip (and real stairs if lighting permits) → consistent `"Stairs ahead"` warning with higher priority than regular obstacles, no spam.

### Phase 4 — On-Demand Read Mode
- **Install (`uv`):** `easyocr` (CPU only, lazy-loaded inside `ocr.py` so startup RAM stays low).
- **Build:** `ocr.py`, wire `POST /api/mode` and `POST /api/ocr/read` + `ocr` WS events.
- **Pass test:** Hold a printed page in front of the webcam, trigger Read Mode → obstacle alerts pause immediately, sharpest of ~5 frames is picked, text is extracted and spoken via Piper, then Walk Mode resumes.

### Phase 5 — Local SQLite Persistence
- **Deps:** Python stdlib `sqlite3` (no new packages).
- **Build:** `db.py` matching [db-schema.md](db-schema.md) exactly; wire `GET/PUT /api/settings`, `GET /api/sessions`, `GET /api/events`, `GET /api/ocr/history`; persist spoken alerts & OCR metadata only.
- **Pass test:** Disconnect Wi-Fi, run Start → Walk → Alert → Read → Stop with the Vite/React dashboard, restart backend, confirm settings and logs persist with **zero** raw frames, BLOBs, steps, or movement paths stored.

---

## 5. CPU & RAM Tuning Checklist (i5-7300U / 7.4 GB RAM)

- Keep `imgsz=320` as default; test `416` only if FPS remains usable.
- Run `frame_skip=2` (or `3` if running both obstacle + stairs models together).
- Consider running stairs detection on alternating inference ticks (e.g., obstacle tick / stairs tick) if running both back-to-back drops FPS too low.
- Optionally export `yolo11n` models to ONNX (`onnxruntime` CPU) in Phase 3 if benchmarks beat PyTorch CPU.
- Never load EasyOCR at server boot — initialize on the first Read Mode request.
- Throttle `/ws/live` JPEG preview frames to ~8–10 FPS max.
