# Phase 2 — Audio & Anti-Spam (`phase-2-audio.md`)

**Goal:** Add **offline Piper TTS** voice alerts (laptop speakers via stdlib `winsound` from memory — zero temp `.wav` files), **path-only distance-zone + direction rules** (*silent outside path; `"slightly left"` / center / `"slightly right"` inside path*), **2-tick flicker filter**, and **priority + cooldown anti-spam** on top of Phase 1's live `yolo11n` + ByteTrack pipeline.

Follow global bans in [AGENTS.md](../../AGENTS.md), backend guardrails in [.agents/rules/backend.md](../../.agents/rules/backend.md), architecture in [backend-plan.md](../backend-plan.md), and exact JSON shapes in [api-contract.md](../api-contract.md).

---

## 1. Dependencies & Voice Model (`uv`, Python 3.11)

```powershell
cd backend
uv pip install --python .\.venv\Scripts\python.exe piper-tts
```

Pin exact installed versions (`piper-tts` + `onnxruntime` CPU if pulled) in `backend/requirements.txt`.

Download **`en_US-lessac-medium`** (`.onnx` + `.onnx.json`) once into `backend/models/` (gitignored) so runtime stays **100% offline**. *(Confirm exact module import path — `piper` vs `piper_tts` — right after installing.)*

Speaker playback uses Windows stdlib **`winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)`** inside the TTS daemon thread (no extra audio dependency, no `.wav` files written to disk).

---

## 2. Allowed Files (Create / Modify)

- `backend/requirements.txt` — pin `piper-tts` (+ direct CPU runtime pin if needed)
- `backend/app/config.py` — `PIPER_VOICE_PATH`, `CORRIDOR_MARGIN = 0.25`, `CORRIDOR_OVERLAP_MIN = 0.25`, `AHEAD_RATIO = 0.30`, `CLOSE_RATIO = 0.55`, `CLOSE_COOLDOWN_SEC = 2.5`, `AHEAD_COOLDOWN_SEC = 5.0`, `GLOBAL_GAP_SEC = 1.0`, `CONFIRM_TICKS = 2`, `SPEECH_ENABLED = True`, `TTS_SPEED = 1.0`
- `backend/app/zones.py` — **NEW:** central 50% walking corridor check (with corner-overlap filter), `quiet` / `ahead` / `close` estimation, 3-lane direction (`slightly left` / center / `slightly right`), and `phrase_for(label, zone, direction)`
- `backend/app/cooldown.py` — **NEW:** 2-tick consecutive flicker filter, priority arbitration (`stairs` > `close` > `ahead`), per-`(source, label)` repeat timers (`close`: `2.5 s`, `ahead`: `5.0 s`), `1.0 s` global minimum gap, and immediate `ahead` → `close` escalation
- `backend/app/tts.py` — **NEW:** offline Piper TTS loader + background daemon worker finishing the current short phrase before playing the highest-priority pending alert; `flush()` clears pending alert on `Stop`; degrades cleanly if voice file is absent
- `backend/app/detector.py` — draw subtle vertical **center-corridor guide lines** + zone-colored bounding boxes (`quiet` grey, `ahead` amber, `close` red)
- `backend/app/main.py` — load Piper voice in lifespan (`models.tts`), run `zones` + `cooldown`, enqueue winning spoken alert to `tts`, broadcast WS `alert` **only when spoken**, flush TTS on `POST /api/session/stop` and shutdown
- `frontend/src/App.tsx` + `frontend/src/index.css` — add prominent **Latest Spoken Alert** banner + small in-memory **Recent Spoken Alerts** list (last 8) alongside the live detections list (no DB, no full Phase 5 dashboard yet)

---

## 3. Hard Bans (Out of Scope for Phase 2)

- **No** stairs model (`stairs.py`) or `video_file` source (Phase 3)
- **No** EasyOCR / Read Mode (`POST /api/mode`, `POST /api/ocr/read`) (Phase 4)
- **No** SQLite DB (`db.py`), `PUT /api/settings`, or history routes (Phase 5)
- **No** cloud TTS, Gemini TTS, browser `speechSynthesis`, or temp `.wav` files written to disk
- **No** emitting WS `alert` for `"quiet"`, out-of-path, unconfirmed (1-tick), or cooldown-suppressed detections
- **No** saving frames, `track_id` histories, bboxes, steps, or movement trajectories

---

## 4. Locked-In Rules (From `/grill-me`)

### 4.1 Path-Only Walking Corridor & Direction (`zones.py`)
Given frame `(W, H)` and bbox `[x1, y1, x2, y2]`:
- **Corridor bounds:** `left = 0.25 * W`, `right = 0.75 * W` (central **50%**; corner objects on the outer 25% sides stay silent).
- **In-path check:** `cx = (x1 + x2) / 2` is inside `[left, right]` **OR** horizontal overlap with `[left, right]` is **`>= 25%`** of corridor width. Otherwise → **`"quiet"`** (silent, even if large). *(In Phase 3, `stairs` can use a wider margin.)*
- **Distance zone (when in path):**
  - `height_ratio = (y2 - y1) / H`, `bottom_ratio = y2 / H`
  - `height_ratio >= 0.55` **or** (`bottom_ratio >= 0.90` and `height_ratio >= 0.40`) → **`"close"`**
  - `height_ratio >= 0.30` → **`"ahead"`**
  - Otherwise → **`"quiet"`**
- **Sub-lane direction (inside corridor only):** split `[left, right]` into 3 equal thirds and compare `cx`:
  - Left third → `f"{Label} {zone}, slightly left"` (e.g., `"Chair ahead, slightly left"`)
  - Middle third → `f"{Label} {zone}"` (e.g., `"Chair ahead"`, `"Person close"`)
  - Right third → `f"{Label} {zone}, slightly right"` (e.g., `"Chair close, slightly right"`)

### 4.2 Flicker Filter, Priority & Cooldown (`cooldown.py`)
- **2-tick flicker filter:** require `(source, label)` to appear in-path (`ahead` or `close`) on **2 consecutive inference ticks** before speaking (kills 1-frame false positives; ~`0.15 s` delay at Phase 1 FPS).
- **Priority (highest wins, max 1 alert per tick):** `stairs` (Phase 3) > `close` obstacle > `ahead` obstacle.
- **Per-`(source, label)` repeat cooldown:**
  - `close`: **`2.5 s`**
  - `ahead`: **`5.0 s`**
- **Global gap:** **`1.0 s`** minimum between *any* two spoken alerts (prevents back-to-back multi-object chatter).
- **Immediate escalation:** transitioning **`ahead` → `close`** (or any `stairs` warning in Phase 3) bypasses both the per-label cooldown and the global gap.

### 4.3 Non-Blocking Piper TTS Worker (`tts.py`)
- Voice: **`en_US-lessac-medium`** loaded once locally from `backend/models/`.
- Dedicated daemon thread plays WAV bytes via `winsound.PlaySound(..., SND_MEMORY)`.
- If a higher-priority alert arrives mid-speech, **finish the current short phrase** (~1 s), then immediately speak the highest-priority pending alert (single overwriteable pending slot — stale lower-priority alerts are dropped).
- `flush()` clears any pending phrase on `Stop`.

---

## 5. Verification Plan

### Automated Unit Tests (`backend/tests/test_phase2.py`)
- `zones.py`: corner bed barely touching outer edge (<25% overlap, center outside) → `"quiet"`; centered chair at medium/large size → `"ahead"` / `"close"`; left/center/right sub-lane phrase formatting.
- `cooldown.py`: 1-tick flicker suppressed, 2nd consecutive tick fires; `close` repeats after `2.5 s`, `ahead` after `5.0 s`; `1.0 s` global gap between different labels; `ahead` → `close` escalates immediately; priority ordering `stairs` > `close` > `ahead`.
- `tts.py`: degrades cleanly when voice file is missing; `flush()` clears pending phrase.

### Real-World Pass Test (Gate to Phase 3)
1. **Wi-Fi OFF**; start backend + frontend Test UI; confirm `GET /api/health` shows `models.obstacle: true`, `models.tts: true`.
2. Click **Start Webcam**:
   - Confirm subtle vertical **corridor lines** appear at 25% and 75% width.
   - Put a **bed / object in the outer corner** → stays **silent** (grey box, not in spoken alerts).
   - Place a **chair / person** inside the corridor (left, center, right) → hear `"slightly left"` / center / `"slightly right"` from laptop speakers **and** see the exact phrase in **Latest Spoken Alert**.
   - Move closer → immediate **`"close"`** alert without waiting for the `5 s` `ahead` cooldown.
   - Hold still → `ahead` repeats ~`5 s`, `close` repeats ~`2.5 s` (no spam).
3. Click **Stop** → pending speech clears immediately, camera releases cleanly.
4. Record measured CPU FPS vs. Phase 1 (`~9.4–15.8 FPS`).

---

## 6. Handoff Summary (Fill After Pass Test — 3–5 Lines)

- **Built:** `zones.py`, `cooldown.py`, `tts.py`, updated `config.py`, `detector.py` (central 50% dashed corridor + zone-colored boxes), `main.py` (`models.tts`, WS `alert` only when spoken), `tests/test_phase2.py`, and frontend Latest/Recent Spoken Alerts display (`App.tsx`, `index.css`).
- **Versions / Voice:** `piper-tts==1.9.2`, `onnxruntime==1.32.0`; local `backend/models/en_US-lessac-medium.onnx` (`63.2 MB`) + `.onnx.json`, playback via Windows stdlib `winsound.PlaySound(..., SND_MEMORY)`.
- **Audio Latency & FPS:** `768 ms` CPU synthesis for `"Chair ahead, slightly left"` (`2.00 s` WAV); live test emitted `ALERT: "Person close"` cleanly (`avg_fps=2.63` during cold-start/overlap window — re-check steady-state FPS during physical speaker test).
- **Known issues / tuning notes:** Restart old Phase 1 backend on port `8000` before testing (`models.tts: true`). Observe whether `en_US-lessac-medium` synthesis competes with YOLO on 2C/4T CPU — switch to `en_US-lessac-low` only if FPS stays low.
- **Ready for Phase 3:** Pending user's offline webcam + laptop speaker pass test.
