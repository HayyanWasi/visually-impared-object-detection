import threading
import time
from pathlib import Path

import cv2
import numpy as np


class WebcamCapture:
    """Background OpenCV capture thread keeping only the latest frame."""

    def __init__(self, index: int = 0) -> None:
        self._index = index
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._cap: cv2.VideoCapture | None = None
        self._latest_frame: np.ndarray | None = None
        self._seq = 0
        self._error: str | None = None
        self._is_video_file = False

    def _open_camera(self) -> cv2.VideoCapture:
        # Prefer DirectShow on Windows for clean open/release; fall back to default.
        cap = cv2.VideoCapture(self._index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(self._index)
        return cap

    def start(self, video_path: Path | None = None) -> None:
        if self._thread and self._thread.is_alive():
            return

        if video_path is not None:
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(f"Could not open video file {video_path.name}")
            self._is_video_file = True
        else:
            cap = self._open_camera()
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(f"Could not open webcam index {self._index}")
            self._is_video_file = False

        self._cap = cap
        self._stop_event.clear()
        self._error = None
        with self._lock:
            self._latest_frame = None
            self._seq = 0

        self._thread = threading.Thread(
            target=self._loop, name="webcam-capture", daemon=True
        )
        self._thread.start()

    def _loop(self) -> None:
        try:
            while not self._stop_event.is_set() and self._cap is not None:
                ok, frame = self._cap.read()
                if not ok:
                    if self._is_video_file:
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        time.sleep(0.03)
                        continue
                    self._error = "Failed to read frame from webcam"
                    time.sleep(0.05)
                    continue
                if self._is_video_file:
                    time.sleep(1.0 / 30.0)
                with self._lock:
                    self._latest_frame = frame
                    self._seq += 1
        finally:
            if self._cap is not None:
                self._cap.release()
                self._cap = None

    def latest(self) -> tuple[int, np.ndarray | None]:
        with self._lock:
            if self._latest_frame is None:
                return self._seq, None
            return self._seq, self._latest_frame.copy()

    @property
    def error(self) -> str | None:
        return self._error

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        with self._lock:
            self._latest_frame = None
