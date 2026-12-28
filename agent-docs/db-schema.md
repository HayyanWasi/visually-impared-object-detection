# Database Schema (`db-schema.md`)

Local **SQLite** database (single file, e.g., `backend/app_data.db`, gitignored via `*.db`). Zero network or external DB service required.

## Strict Data Boundaries

- **Allowed tables only:** `settings`, `sessions`, `event_logs`, `ocr_history`.
- **Forbidden data (never add columns or tables for these):**
  - Raw video frames, screenshots, or image `BLOB`s
  - Individual step guidance
  - Continuous tracking, bounding boxes, coordinates, movement paths, or `track_id` histories
  - Quiet (unspoken) detections

---

## 1. Pragmas (on every connection)

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
```

---

## 2. Tables

### 2.1 `settings`
Singleton row (`id = 1`) holding tunable runtime thresholds and preferences. Created and seeded with defaults on DB init.

```sql
CREATE TABLE IF NOT EXISTS settings (
    id                    INTEGER PRIMARY KEY CHECK (id = 1),
    cooldown_sec          REAL    NOT NULL DEFAULT 2.5  CHECK (cooldown_sec BETWEEN 0.5 AND 10.0),
    ahead_ratio           REAL    NOT NULL DEFAULT 0.30 CHECK (ahead_ratio BETWEEN 0.10 AND 0.90),
    close_ratio           REAL    NOT NULL DEFAULT 0.55 CHECK (close_ratio BETWEEN 0.15 AND 0.95),
    corridor_margin       REAL    NOT NULL DEFAULT 0.25 CHECK (corridor_margin BETWEEN 0.0 AND 0.40),
    conf_threshold        REAL    NOT NULL DEFAULT 0.45 CHECK (conf_threshold BETWEEN 0.10 AND 0.95),
    stairs_conf_threshold REAL    NOT NULL DEFAULT 0.50 CHECK (stairs_conf_threshold BETWEEN 0.10 AND 0.95),
    imgsz                 INTEGER NOT NULL DEFAULT 320  CHECK (imgsz IN (256, 320, 416, 640)),
    frame_skip            INTEGER NOT NULL DEFAULT 2    CHECK (frame_skip BETWEEN 1 AND 10),
    speech_enabled        INTEGER NOT NULL DEFAULT 1    CHECK (speech_enabled IN (0, 1)),
    tts_speed             REAL    NOT NULL DEFAULT 1.0  CHECK (tts_speed BETWEEN 0.5 AND 2.0),
    default_source        TEXT    NOT NULL DEFAULT 'webcam' CHECK (default_source IN ('webcam', 'video_file')),
    updated_at            TEXT    NOT NULL,
    CHECK (close_ratio > ahead_ratio)
);
```

| Column | Type | Meaning |
| :--- | :--- | :--- |
| `id` | `INTEGER` | Always `1` (singleton row) |
| `cooldown_sec` | `REAL` | Minimum seconds before repeating the same spoken alert |
| `ahead_ratio` | `REAL` | Normalized bbox height/position threshold for `"ahead"` zone |
| `close_ratio` | `REAL` | Normalized bbox height/position threshold for `"close"` zone (must exceed `ahead_ratio`) |
| `corridor_margin` | `REAL` | Fraction ignored on left & right edges of the frame (0.25 = central 50%) |
| `conf_threshold` | `REAL` | Minimum YOLO11n confidence for COCO obstacles |
| `stairs_conf_threshold` | `REAL` | Minimum confidence for stairs model (Phase 3) |
| `imgsz` | `INTEGER` | YOLO inference resolution (`320` recommended on i5-7300U CPU) |
| `frame_skip` | `INTEGER` | Run inference every Nth captured frame |
| `speech_enabled` | `INTEGER` | SQLite boolean (`1` = speak alerts, `0` = muted) |
| `tts_speed` | `REAL` | Piper speech rate multiplier |
| `default_source` | `TEXT` | `'webcam'` or `'video_file'` (Phase 3) |
| `updated_at` | `TEXT` | ISO-8601 UTC timestamp of last update |

---

### 2.2 `sessions`
Tracks each Start → Stop testing or demo run.

```sql
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    source      TEXT NOT NULL CHECK (source IN ('webcam', 'video_file')),
    video_name  TEXT,
    notes       TEXT
);
```

| Column | Type | Meaning |
| :--- | :--- | :--- |
| `id` | `INTEGER` | Auto-increment session ID |
| `started_at` | `TEXT` | ISO-8601 UTC timestamp when session started |
| `ended_at` | `TEXT` | ISO-8601 UTC timestamp when stopped (`NULL` while active) |
| `source` | `TEXT` | `'webcam'` or `'video_file'` (Phase 3) |
| `video_name` | `TEXT` | Filename only (inside `backend/test_videos/`), `NULL` for webcam |
| `notes` | `TEXT` | Optional label for grading/testing runs |

---

### 2.3 `event_logs`
Records **spoken alerts only** (after zone rules and cooldown filtering). Does **not** store quiet detections, steps, movement history, coordinates, or track histories.

```sql
CREATE TABLE IF NOT EXISTS event_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL,
    ts          TEXT    NOT NULL,
    source      TEXT    NOT NULL CHECK (source IN ('obstacle', 'stairs')),
    label       TEXT    NOT NULL,
    zone        TEXT    NOT NULL CHECK (zone IN ('ahead', 'close')),
    spoken_text TEXT    NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_event_logs_session_ts
    ON event_logs (session_id, ts DESC);
```

| Column | Type | Meaning |
| :--- | :--- | :--- |
| `id` | `INTEGER` | Auto-increment alert ID |
| `session_id` | `INTEGER` | Foreign key to `sessions.id` |
| `ts` | `TEXT` | ISO-8601 UTC timestamp when the alert was emitted |
| `source` | `TEXT` | `'obstacle'` or `'stairs'` |
| `label` | `TEXT` | Detected class label (e.g., `'person'`, `'chair'`, `'stairs'`) |
| `zone` | `TEXT` | `'ahead'` or `'close'` (never `'quiet'`) |
| `spoken_text` | `TEXT` | Exact phrase sent to Piper TTS (e.g., `'Chair ahead'`) |

---

### 2.4 `ocr_history`
Records printed text read on demand in Read Mode. Text metadata only — no captured images.

```sql
CREATE TABLE IF NOT EXISTS ocr_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     INTEGER NOT NULL,
    ts             TEXT    NOT NULL,
    extracted_text TEXT    NOT NULL,
    char_count     INTEGER NOT NULL CHECK (char_count >= 0),
    duration_ms    INTEGER NOT NULL CHECK (duration_ms >= 0),
    spoken         INTEGER NOT NULL DEFAULT 1 CHECK (spoken IN (0, 1)),
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ocr_history_session_ts
    ON ocr_history (session_id, ts DESC);
```

| Column | Type | Meaning |
| :--- | :--- | :--- |
| `id` | `INTEGER` | Auto-increment OCR record ID |
| `session_id` | `INTEGER` | Foreign key to `sessions.id` |
| `ts` | `TEXT` | ISO-8601 UTC timestamp of the read |
| `extracted_text` | `TEXT` | Text returned by EasyOCR (`""` if empty) |
| `char_count` | `INTEGER` | Character length of `extracted_text` |
| `duration_ms` | `INTEGER` | Capture + EasyOCR processing duration in milliseconds |
| `spoken` | `INTEGER` | SQLite boolean (`1` = spoken by Piper TTS, `0` = not spoken) |

---

## 3. Relationships

```mermaid
erDiagram
    SESSIONS ||--o{ EVENT_LOGS : records
    SESSIONS ||--o{ OCR_HISTORY : records
    SETTINGS {
        int id PK
    }
    SESSIONS {
        int id PK
        text started_at
        text ended_at
        text source
        text video_name
        text notes
    }
    EVENT_LOGS {
        int id PK
        int session_id FK
        text ts
        text source
        text label
        text zone
        text spoken_text
    }
    OCR_HISTORY {
        int id PK
        int session_id FK
        text ts
        text extracted_text
        int char_count
        int duration_ms
        int spoken
    }
```

---

## 4. Schema Rules

1. One source of truth: update this file and [api-contract.md](api-contract.md) together when any field changes.
2. Convert SQLite `INTEGER` booleans (`speech_enabled`, `spoken`) to JSON booleans (`true`/`false`) at the API layer.
3. No `BLOB` columns, no frame paths, no step/movement logs, no `bbox`/`track_id` history anywhere in the database.
