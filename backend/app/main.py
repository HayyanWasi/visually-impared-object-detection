import asyncio
import base64
import cv2
import numpy as np
from pathlib import Path
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.camera import WebcamCapture
from app.config import (
    ALLOWED_ORIGINS,
    CAMERA_INDEX,
    CORRIDOR_MARGIN,
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_FRAME_SKIP,
    DEFAULT_IMGSZ,
    PIPER_VOICE_PATH,
    PREVIEW_JPEG_QUALITY,
    PREVIEW_MAX_FPS,
    SPEECH_ENABLED,
    STAIRS_WEIGHTS_PATH,
    TEST_VIDEOS_DIR,
    TTS_SPEED,
    YOLO_WEIGHTS_PATH,
    utc_now_iso,
)
from app import db
from app.cooldown import AlertCandidate, AlertCooldown
from app.detector import Detection, ObstacleDetector
from app.ocr import OcrReader
from app.stairs import StairsDetector
from app.safety import SafetyDetector
from app.state import AppState
from app.tts import PiperTTSWorker
from app.ws import ConnectionManager, encode_jpeg_b64
from app.zones import assess_zone, phrase_for

state = AppState()
ws_manager = ConnectionManager()
camera = WebcamCapture(index=CAMERA_INDEX)
detector: ObstacleDetector | None = None
stairs_detector: StairsDetector | None = None
safety_detector: SafetyDetector | None = None
door_detector: SafetyDetector | None = None
tts: PiperTTSWorker | None = None
ocr_reader = OcrReader()
db_session_id: int | None = None
cooldown = AlertCooldown()
mobile_cooldown = AlertCooldown()

_loop: asyncio.AbstractEventLoop | None = None
_worker_stop = threading.Event()
_worker_thread: threading.Thread | None = None


class MobileFrameRequest(BaseModel):
    jpeg_b64: str
    mode: Literal["walk", "read"] = "walk"


class ModeRequest(BaseModel):
    mode: Literal["walk", "read"]


class OcrReadRequest(BaseModel):
    resume_walk: bool = True


class StartSessionRequest(BaseModel):
    source: Literal["webcam", "video_file"] = "webcam"
    video_name: str | None = None
    notes: str | None = None


def _emit_ws(message: dict) -> None:
    if _loop is not None and _loop.is_running():
        asyncio.run_coroutine_threadsafe(ws_manager.broadcast(message), _loop)


def _apply_zones_and_alert(
    detections: list[Detection],
    frame_w: int,
    frame_h: int,
    session_id: int | None,
) -> None:
    candidates: list[AlertCandidate] = []
    for det in detections:
        assessment = assess_zone(
            det.bbox,
            frame_w=frame_w,
            frame_h=frame_h,
            corridor_margin=CORRIDOR_MARGIN,
        )
        det.zone = assessment.zone
        det.direction = assessment.direction
        if assessment.zone in ("ahead", "close"):
            candidates.append(
                AlertCandidate(
                    source=det.source,
                    label=det.label,
                    zone=assessment.zone,
                    spoken_text=phrase_for(
                        det.label, assessment.zone, assessment.direction
                    ),
                )
            )

    winner = cooldown.evaluate(candidates, now=time.monotonic())
    if winner is None:
        return

    if tts is not None and SPEECH_ENABLED:
        tts.speak(winner.spoken_text, priority=winner.priority, speed=TTS_SPEED)

    event_id = db.log_event(session_id, winner.source, winner.label, winner.zone, winner.spoken_text)
    _emit_ws(
        {
            "type": "alert",
            "ts": utc_now_iso(),
            "id": event_id,
            "session_id": session_id,
            "source": winner.source,
            "label": winner.label,
            "zone": winner.zone,
            "spoken_text": winner.spoken_text,
        }
    )


def _inference_loop(session_id: int | None) -> None:
    assert detector is not None
    last_seq = 0
    frame_count = 0
    detections: list[Detection] = []
    last_preview_ts = 0.0
    preview_interval = 1.0 / PREVIEW_MAX_FPS
    inf_fps = 0.0

    while not _worker_stop.is_set():
        seq, frame = camera.latest()
        if frame is None or seq == last_seq:
            time.sleep(0.01)
            continue

        last_seq = seq
        frame_count += 1
        h, w = frame.shape[:2]

        if frame_count % DEFAULT_FRAME_SKIP == 1 or DEFAULT_FRAME_SKIP == 1:
            t0 = time.perf_counter()
            detections = detector.track(
                frame,
                imgsz=DEFAULT_IMGSZ,
                conf_threshold=DEFAULT_CONF_THRESHOLD,
            )
            if stairs_detector is not None and stairs_detector.loaded:
                detections = detections + stairs_detector.detect(frame)
            if safety_detector is not None and safety_detector.loaded:
                detections = detections + safety_detector.detect(frame)
            if door_detector is not None and door_detector.loaded:
                detections = detections + door_detector.detect(frame)
            dt = max(time.perf_counter() - t0, 1e-6)
            instant_fps = 1.0 / dt
            inf_fps = (
                instant_fps
                if inf_fps == 0.0
                else (0.7 * inf_fps + 0.3 * instant_fps)
            )
            state.set_fps(inf_fps)
            if state.get_mode() == "walk":
                _apply_zones_and_alert(detections, w, h, session_id)

        now = time.monotonic()
        if now - last_preview_ts >= preview_interval:
            last_preview_ts = now
            annotated = detector.annotate(
                frame, detections, corridor_margin=CORRIDOR_MARGIN
            )
            jpeg_b64 = encode_jpeg_b64(annotated, quality=PREVIEW_JPEG_QUALITY)
            _emit_ws(
                {
                    "type": "frame",
                    "ts": utc_now_iso(),
                    "mode": "walk",
                    "fps": round(inf_fps, 1),
                    "jpeg_b64": jpeg_b64,
                    "detections": [d.to_contract() for d in detections],
                }
            )


def _stop_pipeline() -> None:
    global _worker_thread
    _worker_stop.set()
    if tts is not None:
        tts.flush()
    if _worker_thread and _worker_thread.is_alive():
        _worker_thread.join(timeout=3.0)
    _worker_thread = None
    camera.stop()
    cooldown.reset()
    if detector is not None:
        detector.reset_tracker()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global detector, stairs_detector, safety_detector, door_detector, tts, _loop
    _loop = asyncio.get_running_loop()
    db.init_db()
    try:
        detector = ObstacleDetector(YOLO_WEIGHTS_PATH)
        state.set_model_loaded("obstacle", True)
        state.set_error(None)
    except Exception as exc:
        detector = None
        state.set_model_loaded("obstacle", False)
        state.set_error(str(exc))

    stairs_detector = StairsDetector(STAIRS_WEIGHTS_PATH)
    state.set_model_loaded("stairs", stairs_detector.loaded)
    safety_detector = SafetyDetector(Path(__file__).resolve().parent.parent / "models" / "safety.pt")
    state.set_model_loaded("safety", safety_detector.loaded)
    door_detector = SafetyDetector(Path(__file__).resolve().parent.parent / "models" / "door-pothole.pt")
    state.set_model_loaded("door_pothole", door_detector.loaded)

    try:
        tts = PiperTTSWorker(PIPER_VOICE_PATH, enabled=SPEECH_ENABLED)
        state.set_model_loaded("tts", True)
    except Exception as exc:
        tts = None
        state.set_model_loaded("tts", False)
        print(f"[TTS] Disabled: {exc}")

    try:
        yield
    finally:
        _stop_pipeline()
        if tts is not None:
            tts.close()
            tts = None
        if state.is_running():
            state.stop_session()


app = FastAPI(title="Offline Visual Assistant Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return state.snapshot_health()


@app.get("/api/videos")
def list_videos() -> dict:
    TEST_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    items = sorted(p.name for p in TEST_VIDEOS_DIR.iterdir() if p.suffix.lower() in {".mp4", ".avi", ".mov"})
    return {"items": items}


@app.post("/api/session/start")
def start_session(payload: StartSessionRequest | None = None) -> dict:
    global _worker_thread
    req = payload or StartSessionRequest()
    video_path = None
    if req.source == "video_file":
        if not req.video_name:
            raise HTTPException(status_code=400, detail="video_name is required for video_file source")
        video_path = (TEST_VIDEOS_DIR / Path(req.video_name).name).resolve()
        if not video_path.is_file():
            raise HTTPException(status_code=400, detail=f"Video not found in test_videos: {req.video_name}")
    if state.is_running():
        raise HTTPException(status_code=409, detail="Session is already running")
    if detector is None:
        raise HTTPException(
            status_code=503,
            detail=f"Obstacle model not loaded from {YOLO_WEIGHTS_PATH}",
        )

    try:
        camera.start(video_path=video_path)
    except RuntimeError as exc:
        state.set_error(str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    detector.reset_tracker()
    cooldown.reset()
    _worker_stop.clear()
    global db_session_id
    db_session_id = db.create_session(req.source, req.video_name if req.source == "video_file" else None, req.notes)
    session_info = state.start_session(source=req.source, video_name=req.video_name if req.source == "video_file" else None)
    session_info["session_id"] = db_session_id
    _worker_thread = threading.Thread(
        target=_inference_loop,
        args=(db_session_id,),
        name="inference-worker",
        daemon=True,
    )
    _worker_thread.start()
    _emit_ws(state.snapshot_status())
    return session_info


@app.post("/api/session/stop")
def stop_session() -> dict:
    if not state.is_running():
        raise HTTPException(status_code=409, detail="No active session to stop")
    _stop_pipeline()
    db.end_session(db_session_id)
    result = state.stop_session()
    result["session_id"] = db_session_id
    _emit_ws(state.snapshot_status())
    return result


@app.post("/api/mode")
def set_mode(payload: ModeRequest) -> dict:
    if not state.is_running():
        raise HTTPException(status_code=409, detail="Session is not running")
    state.set_mode(payload.mode)
    if payload.mode == "read" and tts is not None:
        tts.flush()
    _emit_ws(state.snapshot_status())
    return {"mode": payload.mode, "running": True}


@app.post("/api/ocr/read")
def ocr_read(payload: OcrReadRequest | None = None) -> dict:
    req = payload or OcrReadRequest()
    if not state.is_running():
        raise HTTPException(status_code=409, detail="Session is not running")
    state.set_mode("read")
    if tts is not None:
        tts.flush()
    _emit_ws({"type": "ocr", "ts": utc_now_iso(), "status": "capturing"})
    frames = []
    seen = set()
    deadline = time.monotonic() + 2.0
    while len(frames) < 5 and time.monotonic() < deadline:
        seq, frame = camera.latest()
        if frame is not None and seq not in seen:
            seen.add(seq); frames.append(frame)
        time.sleep(0.05)
    if not frames:
        raise HTTPException(status_code=503, detail="No camera frame available")
    _emit_ws({"type": "ocr", "ts": utc_now_iso(), "status": "processing"})
    started = time.perf_counter()
    try:
        text = ocr_reader.read_frames(frames)
    except Exception as exc:
        _emit_ws({"type": "ocr", "ts": utc_now_iso(), "status": "error"})
        raise HTTPException(status_code=503, detail=f"OCR failed: {exc}") from exc
    state.set_model_loaded("ocr", ocr_reader.loaded)
    duration_ms = int((time.perf_counter() - started) * 1000)
    status = "done" if text else "empty"
    spoken = bool(text and tts is not None and SPEECH_ENABLED)
    if spoken:
        _emit_ws({"type": "ocr", "ts": utc_now_iso(), "status": "speaking", "extracted_text": text})
        tts.speak(text, priority=10, speed=TTS_SPEED)
    ocr_id = db.log_ocr(db_session_id, text, duration_ms, spoken)
    result = {"id": ocr_id, "session_id": db_session_id, "ts": utc_now_iso(), "extracted_text": text, "char_count": len(text), "duration_ms": duration_ms, "spoken": spoken, "status": status}
    _emit_ws({"type": "ocr", **result})
    if req.resume_walk:
        state.set_mode("walk")
        _emit_ws(state.snapshot_status())
    return result



def _decode_mobile_frame(jpeg_b64: str):
    raw = jpeg_b64.split(",", 1)[-1]
    data = np.frombuffer(base64.b64decode(raw), dtype=np.uint8)
    frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid mobile frame")
    return frame


@app.post("/api/mobile/frame")
def mobile_frame(payload: MobileFrameRequest) -> dict:
    if detector is None:
        raise HTTPException(status_code=503, detail="Obstacle model not loaded")
    frame = _decode_mobile_frame(payload.jpeg_b64)
    h, w = frame.shape[:2]
    detections = detector.track(frame, imgsz=DEFAULT_IMGSZ, conf_threshold=DEFAULT_CONF_THRESHOLD)
    if stairs_detector is not None and stairs_detector.loaded:
        detections = detections + stairs_detector.detect(frame)
    if safety_detector is not None and safety_detector.loaded:
        detections = detections + safety_detector.detect(frame)
    if door_detector is not None and door_detector.loaded:
        detections = detections + door_detector.detect(frame)
    candidates = []
    for det in detections:
        assessment = assess_zone(det.bbox, frame_w=w, frame_h=h, corridor_margin=CORRIDOR_MARGIN)
        det.zone = assessment.zone
        det.direction = assessment.direction
        if payload.mode == "walk" and assessment.zone in ("ahead", "close"):
            candidates.append(AlertCandidate(source=det.source, label=det.label, zone=assessment.zone, spoken_text=phrase_for(det.label, assessment.zone, assessment.direction)))
    winner = mobile_cooldown.evaluate(candidates, now=time.monotonic()) if candidates else None
    return {"detections": [d.to_contract() for d in detections], "alert": winner.spoken_text if winner else None, "width": w, "height": h}


@app.post("/api/mobile/ocr")
def mobile_ocr(payload: MobileFrameRequest) -> dict:
    frame = _decode_mobile_frame(payload.jpeg_b64)
    try:
        text = ocr_reader.read_frames([frame])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"OCR failed: {exc}") from exc
    state.set_model_loaded("ocr", ocr_reader.loaded)
    return {"extracted_text": text, "status": "done" if text else "empty", "char_count": len(text)}


@app.get("/api/settings")
def settings_get() -> dict:
    return db.get_settings()


@app.put("/api/settings")
def settings_put(payload: dict) -> dict:
    try:
        return db.update_settings(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/sessions")
def sessions_list(limit: int = 20) -> dict:
    return {"items": db.list_rows("sessions", limit)}


@app.get("/api/events")
def events_list(session_id: int | None = None, limit: int = 50) -> dict:
    return {"items": db.list_rows("event_logs", limit, session_id)}


@app.get("/api/ocr/history")
def ocr_history_list(session_id: int | None = None, limit: int = 50) -> dict:
    return {"items": db.list_rows("ocr_history", limit, session_id)}


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(state.snapshot_status())
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
