# API Contract (`api-contract.md`)

Shared REST and WebSocket JSON contract between `backend/` (FastAPI) and `frontend/` (Vite + React + TypeScript).
Keep payloads minimal and consistent (**DRY / KISS**). All traffic stays local on `127.0.0.1` (offline only — no cloud calls, no HTTP polling for live frames or alerts).

- **REST Base URL:** `http://127.0.0.1:8000`
- **WebSocket URL:** `ws://127.0.0.1:8000/ws/live`
- **Timestamps:** ISO-8601 UTC strings (e.g., `"2026-12-28T02:30:00Z"`).
- **Error Format (all non-2xx REST responses):**

```json
{
  "detail": "Human-readable error message"
}
```

---

## 1. Shared Enums

| Field | Allowed Values | Notes |
| :--- | :--- | :--- |
| `mode` | `"idle"` \| `"walk"` \| `"read"` | Current backend mode |
| `source` (camera) | `"webcam"` \| `"video_file"` | Phase 1: `"webcam"` only. Phase 3 adds `"video_file"` for stairs testing. |
| `alert_source` | `"obstacle"` \| `"stairs"` | Distinguishes YOLO COCO obstacle vs. stairs warning |
| `zone` | `"quiet"` \| `"ahead"` \| `"close"` | Only `"ahead"` and `"close"` trigger speech and `event_logs` |
| `ocr_status` | `"capturing"` \| `"processing"` \| `"speaking"` \| `"done"` \| `"empty"` \| `"error"` | Read Mode lifecycle |

---

## 2. REST Endpoints

### 2.1 Health & Status

#### `GET /api/health` (Phase 1+)
Returns backend liveness and runtime status.

```json
{
  "status": "ok",
  "running": true,
  "mode": "walk",
  "camera_source": "webcam",
  "session_id": 12,
  "fps": 4.5,
  "models": {
    "obstacle": true,
    "stairs": false,
    "ocr": false,
    "tts": true
  }
}
```

---

### 2.2 Session & Mode Control

#### `POST /api/session/start` (Phase 1+)
Starts camera capture and creates a `sessions` row (Phase 5). Defaults to `mode: "walk"` and `source: "webcam"`.

Request:
```json
{
  "source": "webcam",
  "video_name": null,
  "notes": null
}
```

Response (`200 OK`):
```json
{
  "session_id": 12,
  "running": true,
  "mode": "walk",
  "source": "webcam",
  "video_name": null,
  "started_at": "2026-12-28T02:30:00Z"
}
```

Errors: `400` if `video_name` is missing/not found in `backend/test_videos/` (Phase 3), `409` if already running, `503` if webcam cannot open.

#### `POST /api/session/stop` (Phase 1+)
Stops capture, flushes queued TTS alerts, and closes the active session row (`ended_at`).

Response (`200 OK`):
```json
{
  "session_id": 12,
  "running": false,
  "mode": "idle",
  "ended_at": "2026-12-28T02:35:10Z"
}
```

Errors: `409` if no session is running.

#### `POST /api/mode` (Phase 4+)
Switches between `"walk"` and `"read"`. Switching to `"read"` pauses obstacle/stairs alerts immediately.

Request:
```json
{
  "mode": "read"
}
```

Response (`200 OK`):
```json
{
  "mode": "read",
  "running": true
}
```

Errors: `400` invalid mode, `409` if session is not running.

---

### 2.3 On-Demand Read Mode (OCR)

#### `POST /api/ocr/read` (Phase 4+)
Pauses obstacle alerts, grabs a sharp frame from the active camera, runs EasyOCR on CPU, speaks the text via Piper TTS, logs text to `ocr_history` (Phase 5), and returns the result. Does **not** return or save image bytes.

Request: empty body (or `{ "resume_walk": true }` — default `true`).

Response (`200 OK`):
```json
{
  "id": 7,
  "session_id": 12,
  "ts": "2026-12-28T02:32:14Z",
  "extracted_text": "Room 204 Computer Lab",
  "char_count": 21,
  "duration_ms": 1840,
  "spoken": true,
  "status": "done"
}
```

When no readable text is found, `status` is `"empty"` and `extracted_text` is `""`.

Errors: `409` if session is not running or OCR is already in progress.

---

### 2.4 Settings

#### `GET /api/settings` (Phase 5; defaults in memory earlier)
Returns the singleton settings record (matches `settings` table in [db-schema.md](db-schema.md)).

Response (`200 OK`):
```json
{
  "cooldown_sec": 2.5,
  "ahead_ratio": 0.30,
  "close_ratio": 0.55,
  "corridor_margin": 0.25,
  "conf_threshold": 0.45,
  "stairs_conf_threshold": 0.50,
  "imgsz": 320,
  "frame_skip": 2,
  "speech_enabled": true,
  "tts_speed": 1.0,
  "default_source": "webcam",
  "updated_at": "2026-12-28T02:30:00Z"
}
```

#### `PUT /api/settings` (Phase 5)
Partial or full update of settings. Backend validates ranges and applies changes immediately to running inference/TTS without restarting.

Request (example partial update):
```json
{
  "cooldown_sec": 3.0,
  "speech_enabled": false
}
```

Response (`200 OK`): full updated settings object (same shape as `GET /api/settings`).

---

### 2.5 History & Sessions (Phase 5)

#### `GET /api/sessions?limit=20`
Returns recent test/demo sessions, newest first.

```json
{
  "items": [
    {
      "id": 12,
      "started_at": "2026-12-28T02:30:00Z",
      "ended_at": "2026-12-28T02:35:10Z",
      "source": "webcam",
      "video_name": null,
      "notes": null
    }
  ]
}
```

#### `GET /api/events?session_id=&limit=50`
Returns **spoken alerts only** (no quiet detections, no steps, no movement trajectories), newest first.

```json
{
  "items": [
    {
      "id": 41,
      "session_id": 12,
      "ts": "2026-12-28T02:31:05Z",
      "source": "obstacle",
      "label": "chair",
      "zone": "ahead",
      "spoken_text": "Chair ahead"
    }
  ]
}
```

#### `GET /api/ocr/history?session_id=&limit=50`
Returns OCR reads (text metadata only, no images), newest first.

```json
{
  "items": [
    {
      "id": 7,
      "session_id": 12,
      "ts": "2026-12-28T02:32:14Z",
      "extracted_text": "Room 204 Computer Lab",
      "char_count": 21,
      "duration_ms": 1840,
      "spoken": true
    }
  ]
}
```

#### `GET /api/videos` (Phase 3+)
Lists available backup `.mp4` / `.avi` / `.mov` filenames inside `backend/test_videos/` for stairs testing.

```json
{
  "items": ["stairs_sample.mp4"]
}
```

---

## 3. WebSocket `/ws/live`

Server-to-client push stream. Every message has a `type` and `ts` field.
Client-to-server messages are not required (use REST for commands to keep control simple and stateless).

### 3.1 `status`
Sent immediately on connect and whenever running state, mode, source, or camera error changes.

```json
{
  "type": "status",
  "ts": "2026-12-28T02:30:00Z",
  "running": true,
  "mode": "walk",
  "source": "webcam",
  "session_id": 12,
  "error": null
}
```

### 3.2 `frame`
Throttled annotated preview frame pushed only while a session is running (target max 8–10 FPS to protect CPU and browser). **Transient live preview only — never saved to SQLite.**

```json
{
  "type": "frame",
  "ts": "2026-12-28T02:30:01Z",
  "mode": "walk",
  "fps": 4.5,
  "jpeg_b64": "<base64-encoded-jpeg>",
  "detections": [
    {
      "label": "chair",
      "confidence": 0.78,
      "zone": "ahead",
      "source": "obstacle",
      "bbox": [140, 120, 320, 410]
    }
  ]
}
```

- `bbox` is `[x1, y1, x2, y2]` in pixel coordinates of the preview frame (transient display data only).

### 3.3 `alert`
Emitted **only when an alert is actually spoken** (after zone filter, priority check, and cooldown anti-spam). Matches `event_logs` rows.

```json
{
  "type": "alert",
  "ts": "2026-12-28T02:31:05Z",
  "id": 41,
  "session_id": 12,
  "source": "obstacle",
  "label": "chair",
  "zone": "ahead",
  "spoken_text": "Chair ahead"
}
```

For stairs warnings: `"source": "stairs"`, `"label": "stairs"`, `"spoken_text": "Stairs ahead"`.

### 3.4 `ocr`
Emitted during Read Mode lifecycle so the dashboard updates without polling.

```json
{
  "type": "ocr",
  "ts": "2026-12-28T02:32:14Z",
  "status": "done",
  "extracted_text": "Room 204 Computer Lab",
  "duration_ms": 1840,
  "error": null
}
```

---

## 4. Contract Rules

1. One source of truth: update this file first before changing any endpoint or payload field in backend or frontend.
2. No base64 frames or image data in REST history endpoints or SQLite.
3. No individual step guidance, movement paths, or continuous tracking coordinates in `alert` or `event_logs`.
4. All endpoints stay strictly local (`127.0.0.1` / `localhost` CORS only).
