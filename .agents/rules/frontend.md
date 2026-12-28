---
trigger: glob
globs: "**/frontend/**"
description: Rules for frontend/ (Vite + React + TypeScript, offline-only dashboard, zero browser AI, WebSocket live updates)
---

# Frontend Rules (`frontend/`)

Folder-scoped rules for the offline Vite + React + TypeScript dashboard. Inherit global bans, pitch framing, and phase gates from root [AGENTS.md](../../AGENTS.md). Follow [api-contract.md](../../agent-docs/api-contract.md) for all REST and WebSocket payloads.

## Stack & Verified Environment

- **Stack:** Vite `^8.4.6`, React `^19.3.1`, React DOM `^19.3.1`, TypeScript `^7.1.2`, `@vitejs/plugin-react` `^6.4.0`.
- **Node / npm:** Node `v26.15.1` / npm `11.21.3`. PowerShell blocks `npm.ps1` — always run **`npm.cmd`**.
- **Current state:** Phase 1/2 Test UI (`Start Webcam` / `Stop`, status pills, FPS, **Latest Spoken Alert** banner, **Recent Spoken Alerts** list — last 8 in memory only, no DB yet — live `/ws/live` preview with dashed 25%/75% corridor lines, and zone-tagged detections). Full dashboard (Walk/Read toggle, settings, SQLite history) waits for **Phase 5**.

## Commands (Verified)

```powershell
cd frontend
npm.cmd run dev        # http://127.0.0.1:5173 (strictPort)
npm.cmd run typecheck  # tsc --noEmit
npm.cmd run build      # tsc --noEmit && vite build
```

## Key Paths

- `frontend/vite.config.ts` — Bound strictly to `127.0.0.1:5173` (matches backend CORS)
- `frontend/tsconfig.json` & `frontend/src/vite-env.d.ts` — Strict TS config with Vite client types
- `frontend/index.html` — Inline SVG favicon (zero external asset requests)
- `frontend/src/App.tsx` — WebSocket client (`status`, `frame`, `alert`), Start/Stop REST controls, Latest/Recent Spoken Alerts display
- `frontend/src/index.css` — System font stack only, light/dark friendly, zone color badges (`quiet` / `ahead` / `close`)

## Strict Frontend Rules

- **DRY & KISS:** Minimal, clear components; add multi-component structure (`api/`, `types/`, `components/`) only in Phase 5.
- **Zero browser AI:** Never load ML/CV/OCR/TTS models or WASM inference in the frontend.
- **Zero external requests / CDNs:** No Google Fonts, CDN scripts/icons, analytics, or remote images. Use system fonts and inline SVG only.
- **No HTTP polling for live state:** Use `ws://127.0.0.1:8000/ws/live` for `status`, `frame`, `alert`, and `ocr` updates; use REST only for commands and history queries.
- **API contract first:** Keep TypeScript interfaces aligned 1-for-1 with [api-contract.md](../../agent-docs/api-contract.md).
- **Local-only:** Target `http://127.0.0.1:8000` / `ws://127.0.0.1:8000/ws/live` only.
- **Pitch reminder:** Dashboard is for testing, grading, settings, logs, and caregivers — not for a visually impaired user to view while walking.
- **Rule frontmatter note:** In Antigravity `.agents/rules/*.md`, keep `globs` as a **string** (`"**/frontend/**"`), never a YAML array.
- **Never commit:** `frontend/node_modules/`, `frontend/dist/`.
