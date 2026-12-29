import threading
from typing import Literal

from app.config import utc_now_iso

Mode = Literal["idle", "walk", "read"]
CameraSource = Literal["webcam", "video_file"]


class AppState:
    """Thread-safe runtime state (in-memory only for Phase 1)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._mode: Mode = "idle"
        self._camera_source: CameraSource = "webcam"
        self._session_id: int | None = None
        self._next_session_id = 1
        self._fps = 0.0
        self._error: str | None = None
        self._models = {
            "obstacle": False,
            "stairs": False,
            "ocr": False,
            "tts": False,
        }

    def set_model_loaded(self, name: str, loaded: bool) -> None:
        with self._lock:
            self._models[name] = loaded

    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def start_session(self, source: CameraSource = "webcam", video_name: str | None = None) -> dict:
        with self._lock:
            session_id = self._next_session_id
            self._next_session_id += 1
            self._session_id = session_id
            self._running = True
            self._mode = "walk"
            self._camera_source = source
            self._fps = 0.0
            self._error = None
            return {
                "session_id": session_id,
                "running": True,
                "mode": "walk",
                "source": source,
                "video_name": video_name,
                "started_at": utc_now_iso(),
            }

    def stop_session(self) -> dict:
        with self._lock:
            session_id = self._session_id
            self._running = False
            self._mode = "idle"
            self._fps = 0.0
            return {
                "session_id": session_id,
                "running": False,
                "mode": "idle",
                "ended_at": utc_now_iso(),
            }

    def set_mode(self, mode: Mode) -> None:
        with self._lock:
            self._mode = mode

    def get_mode(self) -> Mode:
        with self._lock:
            return self._mode

    def set_fps(self, fps: float) -> None:
        with self._lock:
            self._fps = round(max(0.0, fps), 1)

    def set_error(self, error: str | None) -> None:
        with self._lock:
            self._error = error

    def snapshot_health(self) -> dict:
        with self._lock:
            return {
                "status": "ok",
                "running": self._running,
                "mode": self._mode,
                "camera_source": self._camera_source,
                "session_id": self._session_id,
                "fps": self._fps,
                "models": dict(self._models),
            }

    def snapshot_status(self) -> dict:
        with self._lock:
            return {
                "type": "status",
                "ts": utc_now_iso(),
                "running": self._running,
                "mode": self._mode,
                "source": self._camera_source,
                "session_id": self._session_id,
                "error": self._error,
            }
