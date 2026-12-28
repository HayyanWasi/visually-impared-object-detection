# Teammate Handoff — Haider (Phases 3, 4 & 5)

Read this file first (and tell your AI coding agent to read [AGENTS.md](AGENTS.md), [.agents/rules/backend.md](.agents/rules/backend.md), [.agents/rules/frontend.md](.agents/rules/frontend.md), [agent-docs/api-contract.md](agent-docs/api-contract.md), [agent-docs/db-schema.md](agent-docs/db-schema.md), and [agent-docs/backend-plan.md](agent-docs/backend-plan.md)).

> **Branch-per-phase rule:** Never push directly to `main`. Create one branch per phase from `main` (`phase-3-stairs`, `phase-4-ocr`, `phase-5-ui-db`), push that branch, and merge to `main` only after passing the physical webcam/speaker test.

---

## 1. What Hayyan Already Built

| Phase | Status | Summary |
| :--- | :---: | :--- |
| **Base Setup** | DONE | `AGENTS.md`, `.agents/rules/{backend,frontend}.md`, `agent-docs/{api-contract,db-schema,backend-plan}.md`, `.gitignore`, `uv` Python `3.11.18` (`backend/.venv`), Vite + React + TS (`frontend/`). |
| **Phase 1 — Backend Core** | **PASSED** | `backend/app/{config,state,camera,detector,ws,main}.py` — OpenCV `HP HD Camera` capture thread (single latest-frame slot), local `yolo11n.pt` (COCO) + **ByteTrack** (`track_id` in memory only), `/ws/live` throttled preview (`~9.4–15.8 FPS` CPU at `imgsz=320`, `frame_skip=2`). Verified live on `bed`, `chair`, `person`. |
| **Phase 2 — Audio & Anti-Spam** | **IMPLEMENTED** *(Hayyan signing off on speakers)* | `backend/app/{zones,cooldown,tts}.py` + updated `detector.py`, `main.py`, `tests/test_phase2.py` (8/8 unit tests passed), and minimal spoken-alert banner in `frontend/src/App.tsx`. Uses **Piper TTS** (`en_US-lessac-medium.onnx`, `winsound.SND_MEMORY` — zero temp `.wav` files), central 50% corridor + 25% corner-overlap filter, `"slightly left"` / center / `"slightly right"`, 2-tick flicker filter, `close 2.5 s` / `ahead 5.0 s` / `1.0 s` global gap, and priority (`stairs` > `close` > `ahead` already coded in `cooldown.py`). |

**Not built yet:**
- No stairs model (`stairs.py`) or `video_file` source (your **Phase 3**)
- No EasyOCR or Read Mode (your **Phase 4**)
- No SQLite DB (`db.py` not initialized) or full dashboard UI (your **Phase 5**)

*(Hayyan will finish Phase 2 physical speaker sign-off / threshold tuning and any remaining tasks outside Phases 3–5.)*

---

## 2. Local Setup on Your Machine

Model weights and venvs are **gitignored** — set them up locally once:
1. Follow [README.md](README.md) (`uv` + Python `3.11`, install CPU PyTorch wheels **first**, then `-r requirements.txt`).
2. Download `yolo11n.pt` and `en_US-lessac-medium` into `backend/models/`.
3. Run `npm.cmd install` in `frontend/` *(PowerShell blocks `npm.ps1` — always use `npm.cmd`)*.
4. When running Uvicorn with reload, **always** pass `--reload-dir app` so WatchFiles ignores `.venv/`.

---

## 3. Your Next Goals & Mandatory Tools / Models

### Goal 1 — Phase 3: Stairs Warning (`branch: phase-3-stairs`)

> **IMPORTANT — We do NOT have the stairs model yet!**
> You **must** train or supply it using the exact dataset & model plan below so both teammates and agents stay aligned:

- **Dataset (MUST use for training):** **[`stairs-detection-omdhg`](https://universe.roboflow.com/stairs-detection-6bozl/stairs-detection-omdhg)** (Roboflow Universe, **5,914 images**, `640×640`, single class **`stairs`**, CC BY 4.0, YOLOv11 export format; free Roboflow account required to download).
- **Base model (MUST use):** Fine-tune **`yolo11n.pt`** — **object detection only** (**NOT** `-seg`, **NOT** `yolo11s/m/l/x`, to stay fast on CPU-only i5-7300U / 7.4 GB RAM).
- **Where to train:** Off-laptop on **Kaggle or Colab GPU** (training only — never runtime).
- **Required augmentations:** Dark indoor matte tiles + bright side window backlighting are our target stairwell case — add brightness/contrast/`hsv_v` jitter, mild blur/shadow; avoid vertical flips.
- **Honest evaluation:** Keep a **15–20 s real stairs video** in `backend/test_videos/` (gitignored) strictly **held out** from training so test results are real.
- **Where weights go:** Save finished `best.pt` (and optionally CPU-benchmarked `best.onnx`) into `backend/models/` (**gitignored — never commit**).
- **Backend changes required:**
  - Create `backend/app/stairs.py` (gracefully degrades with `models.stairs: false` if weights missing).
  - Add looping `video_file` source support in `backend/app/camera.py` (for `backend/test_videos/`).
  - Wire `GET /api/videos` and allow `source: "video_file"` in `POST /api/session/start` per [agent-docs/api-contract.md](agent-docs/api-contract.md).
  - Feed `stairs` detections (`source="stairs"`, `label="stairs"`) into `zones.py` + `cooldown.py` (priority **`stairs` > `close` > `ahead`** is already implemented!). Presence warning only — **no** step guidance.
  - Note: Check CPU FPS when running obstacle + stairs models together; alternate ticks or test ONNX CPU export if FPS drops too low.
- **Spec:** Write `agent-docs/phases/phase-3-stairs.md` before coding, pass physical test on backup clip/real stairs, fill handoff summary, push `phase-3-stairs`, then merge to `main`.

---

### Goal 2 — Phase 4: On-Demand Read Mode (`branch: phase-4-ocr`)

- **Tool (MUST use):** **`easyocr`** (`gpu=False`, **lazy-loaded** inside `backend/app/ocr.py` only when Read Mode runs — respects 7.4 GB RAM budget).
- **Backend changes required:**
  - Create `backend/app/ocr.py`: grab ~5 frames, pick the sharpest via **Laplacian variance**, run EasyOCR (`en`, CPU), join lines cleanly.
  - Wire `POST /api/mode` (`"walk"` / `"read"`) and `POST /api/ocr/read` + `/ws/live` `ocr` lifecycle events per [agent-docs/api-contract.md](agent-docs/api-contract.md).
  - Immediately pause obstacle/stairs alerts and call `tts.flush()` before speaking OCR text via Piper TTS (`en_US-lessac-medium`).
  - Do **not** save or return captured image bytes.
- **Spec & test:** Write `agent-docs/phases/phase-4-ocr.md`, test holding a printed page in front of the webcam (alerts pause → sharp frame read → Piper speaks → Walk resumes), push `phase-4-ocr`, merge to `main`.

---

### Goal 3 — Phase 5: SQLite Database & Full Web App UI (`branch: phase-5-ui-db`)

- **Database (MUST use):** Local **SQLite** via Python stdlib **`sqlite3`** (`WAL` mode + `PRAGMA foreign_keys = ON`, file gitignored via `*.db`).
  - Create `backend/app/db.py` matching [agent-docs/db-schema.md](agent-docs/db-schema.md) **exactly**.
  - **Allowed tables ONLY:** `settings`, `sessions`, `event_logs` (**spoken alerts only**), `ocr_history`.
  - **HARD BAN:** Never store raw frames, image `BLOB`s, quiet detections, `track_id` histories, bboxes, step guidance, or movement trajectories.
  - Wire `GET/PUT /api/settings`, `GET /api/sessions`, `GET /api/events`, `GET /api/ocr/history` and persist sessions, spoken alerts, and OCR text metadata.
- **Frontend (MUST use):** **Vite + React + TypeScript** (`frontend/` — already set up!).
  - Expand the existing Test UI into the full dashboard: Start/Stop, Camera vs. Backup Video selector, Walk/Read Mode toggle, live `/ws/live` preview, Spoken Alert banner, Settings panel, and Event/OCR/Sessions history tabs.
  - **Zero AI models** and **zero external CDN requests / fonts / icons** in the browser. **No HTTP polling** for live state.
  - Verify `npm.cmd run build` passes cleanly.
- **Spec & test:** Write `agent-docs/phases/phase-5-ui-db.md`, turn **Wi-Fi OFF**, run full Start → Walk → Alert → Read → Stop → Restart flow and verify logs/settings persist, push `phase-5-ui-db`, merge to `main`.

---

## 4. Non-Negotiable Rules (Same Pace & Safety)

- Keep code **DRY** and **KISS**. Update `agent-docs/api-contract.md` / `db-schema.md` **first** before changing any endpoint, WS event, or column.
- Use **Context7** before writing new library API code (`easyocr`, `onnxruntime`, etc.).
- **Cut / Out of scope:** No cloud APIs, Gemini TTS, Vercel, live Kaggle hosting, React Native, VLMs, LangGraph/Agentic AI, or turn-by-turn navigation.
- **Never commit:** `*.pt`, `*.onnx`, `*.onnx.json`, `*.wav`, `*.mp4`, `*.db`, `backend/.venv/`, `frontend/node_modules/`.
