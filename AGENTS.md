# AGENTS.md

Global rules, hard bans, architecture decisions, and environment notes for this project. Keep this file at the repository root.

## 1. Project Goal & Pitch Framing

- Build a **100% local, offline full-stack web app** on the laptop that helps visually impaired users detect large obstacles ahead, hear warnings when stairs are ahead (presence warning only — does *not* guide individual steps), and listen to printed text on demand.
- **Pitch / Report Note:** The **web dashboard** is strictly for testing, grading, settings, logs, and caregivers — **not** for a visually impaired user to look at while walking. The end user relies solely on voice alerts.

## 2. Locked-In Architecture & Tech Stack (Offline Only)

- **Backend (`backend/`):** Python **3.11** managed with **`uv`**, FastAPI, WebSockets, PyTorch, OpenCV, YOLO11n + ByteTrack, EasyOCR, Piper TTS (offline `.onnx` voice model).
  - OpenCV captures the webcam directly in the Python backend.
  - WebSockets push live alerts and throttled preview frames to the frontend (no HTTP polling).
  - Start with webcam capture and COCO obstacle detection first; add backup video-file input later in Phase 3 to test stairs.
- **Frontend (`frontend/`):** **Vite + React + TypeScript**.
  - Shows Start/Stop, Walk vs. Read Mode toggle, settings, live preview, and event/OCR history.
  - **Zero AI models** and **zero external CDN requests** in the browser.
- **Database (Local):** **SQLite** (single local `.db` file; no Wi-Fi required).
  - Allowed tables only: `settings`, `sessions`, `event_logs` (spoken alerts only), `ocr_history`.
- **Voice Output:** **Piper TTS** offline `.onnx` voice model. Laptop speakers for demo; Bluetooth earphones listed as the intended real-world option.
- **Training Only (Not Runtime):** Kaggle or Colab to fine-tune `yolo11n` on **`stairs-detection-omdhg`** (Roboflow, 5,914 imgs, single class `stairs`, CC BY 4.0), then download finished weights to `backend/models/` for local CPU inference.

## 3. Hard Bans

- **No cloud / online runtime dependencies:** No cloud APIs, no Gemini TTS, no live Kaggle hosting, no Vercel, no CDN fonts/assets.
- **No out-of-scope features (cut for future work):** No turn-by-turn navigation, no React Native mobile app, no Vision-Language Models (VLMs), no LangGraph/Agentic AI.
- **No browser-side AI:** Zero ML/CV models run in the frontend.
- **No raw frames, steps, or movement history in DB:** Do **not** store video frames, image BLOBs, individual step guidance, or continuous tracking/movement trajectories in SQLite. Only `settings`, `sessions`, `event_logs` (spoken alerts), and `ocr_history`.
- **No phase skipping:** Do not move to the next phase until the current phase passes a physical test on the webcam and speakers.
- **No unsolicited docs/scaffolding:** Do not create remaining `agent-docs/phases/*.md` specs (`phase-3`–`phase-5`) until explicitly requested.

## 4. Environment Constraints (This Machine)

- **Hardware:** Intel Core i5-7300U @ 2.60 GHz (2C / 4T), **7.4 GB RAM**, Intel HD Graphics 620 (**CPU-only, no CUDA**), built-in `HP HD Camera`.
- **Python:** Use **`uv`** with **Python 3.11** for `backend/.venv` (the system default is Python 3.15, which lacks wheels for parts of the ML stack).
- **Performance:** Keep models nano/lightweight (e.g., `yolo11n`, low `imgsz`, configurable frame skipping). Lazy-load or run EasyOCR strictly on demand in Read Mode to respect the 7.4 GB RAM budget.
- **Node / PowerShell:** Node `v26.15.1` / npm `11.21.3`. PowerShell blocks `npm.ps1` via ExecutionPolicy — always use **`npm.cmd`** in PowerShell commands.

## 5. Planned Folder Structure

```text
project-root/
├── AGENTS.md                  # Global rules, branch workflow & hard bans (this file)
├── README.md                  # Project overview & quick local setup
├── HAIDER_HANDOFF.md          # Teammate handoff (Haider: Phases 3, 4, 5)
├── .gitignore                 # Ignore venv, node_modules, models, test_videos, *.db
├── .agents/rules/
│   ├── backend.md             # Folder-scoped rules for backend/**
│   └── frontend.md            # Folder-scoped rules for frontend/**
├── agent-docs/
│   ├── api-contract.md        # Shared REST + WebSocket JSON format
│   ├── db-schema.md           # Tables and columns
│   ├── backend-plan.md        # Backend Phase 1-5 roadmap & stairs training plan
│   └── phases/
│       ├── phase-1-core.md    # Phase 1 spec + handoff (PASSED)
│       └── phase-2-audio.md   # Phase 2 spec + handoff (add phase 3-5 on request)
├── backend/
│   ├── app/                   # main, config, state, camera, detector, ws, zones, cooldown, tts
│   ├── tests/                 # test_phase2.py (8/8 unit tests)
│   ├── models/                # yolo11n.pt, en_US-lessac-medium.onnx (+ future stairs weights; gitignored)
│   ├── test_videos/           # Backup stairs clip (gitignored)
│   └── requirements.txt
└── frontend/
    ├── src/                   # Vite + React + TypeScript UI & WebSocket client
    └── package.json
```

## 6. Build Phases (Gated)

1. **Phase 1 — Backend Core (PASSED):** FastAPI + OpenCV webcam (`HP HD Camera`) + `yolo11n.pt` + ByteTrack (COCO only; verified live `bed`/`chair`/`person` at ~9.4–15.8 FPS CPU; no `door` or `stairs` yet) + minimal Test UI.
2. **Phase 2 — Audio & Anti-Spam (IMPLEMENTED — awaiting physical speaker sign-off):** Offline Piper TTS (`en_US-lessac-medium`, in-memory `winsound`), central 50% walking corridor + corner-overlap filter, `"slightly left"` / center / `"slightly right"`, 2-tick flicker filter, `close 2.5 s` / `ahead 5.0 s` / `1.0 s` global gap + spoken alerts strip in Test UI.
3. **Phase 3 — Stairs Warning (NEXT):** Fine-tuned `yolo11n` (`stairs-detection-omdhg`) + backup video-file source option for stairs testing.
4. **Phase 4 — On-Demand Read Mode:** Pause obstacle alerts, grab one sharp frame, run EasyOCR, and speak the text.
5. **Phase 5 — Database & Web App UI:** Local SQLite logging (not initialized yet) + full Vite/React/TS dashboard connected via REST and WebSocket.

## 7. Known Limits (Include in Report)

- Flat webcams cannot reliably measure exact distance in meters; box size and bottom position are rough estimates (consider a small local Depth Anything model only later if rules fail and FPS remains acceptable).
- Flat cameras struggle with stairs going down, drop-offs, glass doors, fast traffic, shadows, and dim lighting.
- Keep a 15–20 s backup video of real stairs ready for demo-day lighting/room issues.

## 8. Coding & Workflow Conventions

- Keep code **DRY** (Don't Repeat Yourself) and **KISS** (Keep It Simple, Stupid) — avoid duplication and unnecessary abstractions.
- Keep each phase strictly scoped to its allowed files and hard bans, with a real-world pass test and a 3–5 line handoff summary before moving on.
- **Git branch-per-phase workflow (MANDATORY for all teammates & agents):**
  - Never commit or push new phase work directly to `main`.
  - Branch from updated `main` using one branch per phase: `phase-1-core`, `phase-2-audio`, `phase-3-stairs`, `phase-4-ocr`, `phase-5-ui-db`.
  - Push each phase branch to `origin` (`git push -u origin <phase-branch>`) and merge into `main` only after its physical pass test succeeds.
  - Check `git status` before every commit to confirm no weights, videos, databases, `.venv/`, or `node_modules/` are staged.
- Never commit model weights (`*.pt`, `*.onnx`), test videos, SQLite databases (`*.db`), generated audio (`*.wav`), virtualenvs, or `node_modules`.
- Keep backend inference decoupled from the camera capture thread and TTS worker so speech and preview never freeze.
- Do not fabricate endpoints, schema fields, or commands before their phase is created; follow `agent-docs/` once authored.
