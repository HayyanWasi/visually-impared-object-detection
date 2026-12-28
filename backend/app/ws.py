import base64
import threading

import cv2
import numpy as np
from fastapi import WebSocket


class ConnectionManager:
    """Tracks connected /ws/live clients and broadcasts JSON payloads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._clients.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            if websocket in self._clients:
                self._clients.remove(websocket)

    async def broadcast(self, message: dict) -> None:
        with self._lock:
            targets = list(self._clients)
        if not targets:
            return
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        if dead:
            with self._lock:
                for ws in dead:
                    if ws in self._clients:
                        self._clients.remove(ws)


def encode_jpeg_b64(frame: np.ndarray, quality: int = 70) -> str:
    ok, buf = cv2.imencode(
        ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)]
    )
    if not ok:
        raise RuntimeError("Failed to encode preview frame as JPEG")
    return base64.b64encode(buf.tobytes()).decode("ascii")
