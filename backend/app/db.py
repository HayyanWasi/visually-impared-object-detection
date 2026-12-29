import sqlite3, threading
from pathlib import Path
from app.config import BACKEND_DIR, utc_now_iso
DB_PATH = BACKEND_DIR / "app_data.db"
_lock = threading.Lock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id=1), cooldown_sec REAL NOT NULL DEFAULT 2.5 CHECK (cooldown_sec BETWEEN 0.5 AND 10.0), ahead_ratio REAL NOT NULL DEFAULT 0.30 CHECK (ahead_ratio BETWEEN 0.10 AND 0.90), close_ratio REAL NOT NULL DEFAULT 0.55 CHECK (close_ratio BETWEEN 0.15 AND 0.95), corridor_margin REAL NOT NULL DEFAULT 0.25 CHECK (corridor_margin BETWEEN 0.0 AND 0.40), conf_threshold REAL NOT NULL DEFAULT 0.45 CHECK (conf_threshold BETWEEN 0.10 AND 0.95), stairs_conf_threshold REAL NOT NULL DEFAULT 0.50 CHECK (stairs_conf_threshold BETWEEN 0.10 AND 0.95), imgsz INTEGER NOT NULL DEFAULT 320 CHECK (imgsz IN (256,320,416,640)), frame_skip INTEGER NOT NULL DEFAULT 2 CHECK (frame_skip BETWEEN 1 AND 10), speech_enabled INTEGER NOT NULL DEFAULT 1 CHECK (speech_enabled IN (0,1)), tts_speed REAL NOT NULL DEFAULT 1.0 CHECK (tts_speed BETWEEN 0.5 AND 2.0), default_source TEXT NOT NULL DEFAULT 'webcam' CHECK (default_source IN ('webcam','video_file')), updated_at TEXT NOT NULL, CHECK (close_ratio > ahead_ratio));
CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, ended_at TEXT, source TEXT NOT NULL CHECK (source IN ('webcam','video_file')), video_name TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS event_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, ts TEXT NOT NULL, source TEXT NOT NULL CHECK (source IN ('obstacle','stairs')), label TEXT NOT NULL, zone TEXT NOT NULL CHECK (zone IN ('ahead','close')), spoken_text TEXT NOT NULL, FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_event_logs_session_ts ON event_logs(session_id, ts DESC);
CREATE TABLE IF NOT EXISTS ocr_history (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, ts TEXT NOT NULL, extracted_text TEXT NOT NULL, char_count INTEGER NOT NULL CHECK (char_count>=0), duration_ms INTEGER NOT NULL CHECK (duration_ms>=0), spoken INTEGER NOT NULL DEFAULT 1 CHECK (spoken IN (0,1)), FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_ocr_history_session_ts ON ocr_history(session_id, ts DESC);
"""
def _conn():
    c=sqlite3.connect(DB_PATH); c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=5000")
    return c
def init_db():
    with _lock, _conn() as c:
        c.executescript(SCHEMA)
        c.execute("INSERT OR IGNORE INTO settings(id,updated_at) VALUES(1,?)",(utc_now_iso(),))
def get_settings():
    init_db()
    with _conn() as c: row=dict(c.execute("SELECT * FROM settings WHERE id=1").fetchone())
    row.pop("id",None); row["speech_enabled"]=bool(row["speech_enabled"]); return row
def update_settings(values):
    allowed={"cooldown_sec","ahead_ratio","close_ratio","corridor_margin","conf_threshold","stairs_conf_threshold","imgsz","frame_skip","speech_enabled","tts_speed","default_source"}
    data={k:(int(v) if k=="speech_enabled" else v) for k,v in values.items() if k in allowed and v is not None}
    if data:
        sets=", ".join(f"{k}=?" for k in data)
        with _lock, _conn() as c: c.execute(f"UPDATE settings SET {sets}, updated_at=? WHERE id=1",(*data.values(),utc_now_iso()))
    return get_settings()
def create_session(source,video_name=None,notes=None):
    init_db()
    with _lock, _conn() as c:
        cur=c.execute("INSERT INTO sessions(started_at,source,video_name,notes) VALUES(?,?,?,?)",(utc_now_iso(),source,video_name,notes)); return cur.lastrowid
def end_session(session_id):
    if session_id:
        with _lock, _conn() as c: c.execute("UPDATE sessions SET ended_at=? WHERE id=? AND ended_at IS NULL",(utc_now_iso(),session_id))
def log_event(session_id,source,label,zone,spoken_text):
    if not session_id: return None
    with _lock, _conn() as c:
        cur=c.execute("INSERT INTO event_logs(session_id,ts,source,label,zone,spoken_text) VALUES(?,?,?,?,?,?)",(session_id,utc_now_iso(),source,label,zone,spoken_text)); return cur.lastrowid
def log_ocr(session_id,text,duration_ms,spoken):
    if not session_id: return None
    with _lock, _conn() as c:
        cur=c.execute("INSERT INTO ocr_history(session_id,ts,extracted_text,char_count,duration_ms,spoken) VALUES(?,?,?,?,?,?)",(session_id,utc_now_iso(),text,len(text),duration_ms,int(spoken))); return cur.lastrowid
def list_rows(table,limit=50,session_id=None):
    init_db(); limit=max(1,min(limit,200))
    q=f"SELECT * FROM {table}"; args=[]
    if session_id is not None and table!="sessions": q+=" WHERE session_id=?"; args.append(session_id)
    q+=" ORDER BY id DESC LIMIT ?"; args.append(limit)
    with _conn() as c: rows=[dict(r) for r in c.execute(q,args)]
    for r in rows:
        if "spoken" in r: r["spoken"]=bool(r["spoken"])
    return rows
