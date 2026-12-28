# visually-impared-object-detection

100% local, offline full-stack web app that helps visually impaired users detect large obstacles ahead, hear warnings when stairs are ahead (presence warning only — does *not* guide individual steps), and listen to printed text on demand via **Piper TTS**.

> **Pitch note:** The web dashboard is strictly for testing, grading, settings, logs, and caregivers — **not** for a visually impaired user to look at while walking. The end user relies solely on offline voice alerts.

## Quick Start (Local, Offline After Setup)

### 1. Backend (`uv` + Python 3.11, CPU-only)
```powershell
cd backend
uv venv --python 3.11 .venv
uv pip install --python .\.venv\Scripts\python.exe --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu torchvision==0.29.2+cpu
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt

# One-time local model downloads (gitignored under backend/models/)
.\.venv\Scripts\python.exe -c "from ultralytics import YOLO; YOLO(r'models\yolo11n.pt')"
.\.venv\Scripts\python.exe -m piper_tts.download_voices --download-dir models en_US-lessac-medium

# Run backend (use --reload-dir app if enabling --reload so WatchFiles ignores .venv/)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (Vite + React + TypeScript)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev   # http://127.0.0.1:5173
```

*(On PowerShell, use `npm.cmd` because `npm.ps1` may be blocked by ExecutionPolicy.)*

## Key Docs

- [AGENTS.md](AGENTS.md) — global rules, hard bans, and **branch-per-phase Git workflow**
- [HAIDER_HANDOFF.md](HAIDER_HANDOFF.md) — concise status & exact next steps for **Haider** (Phases 3, 4, and 5)
- [agent-docs/api-contract.md](agent-docs/api-contract.md) — shared REST & WebSocket JSON contract
- [agent-docs/db-schema.md](agent-docs/db-schema.md) — SQLite schema (4 tables only, no frames/steps/moves)
- [agent-docs/backend-plan.md](agent-docs/backend-plan.md) — backend architecture & stairs training plan
