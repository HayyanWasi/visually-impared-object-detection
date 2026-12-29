from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BACKEND_DIR / "models"
YOLO_WEIGHTS_PATH = MODELS_DIR / "yolo11n.pt"
PIPER_VOICE_NAME = "en_US-lessac-medium"
PIPER_VOICE_PATH = MODELS_DIR / f"{PIPER_VOICE_NAME}.onnx"
STAIRS_WEIGHTS_PATH = MODELS_DIR / "stairs.pt"
TEST_VIDEOS_DIR = BACKEND_DIR / "test_videos"
STAIRS_CONF_THRESHOLD = 0.50

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

CAMERA_INDEX = 0
DEFAULT_IMGSZ = 320
DEFAULT_FRAME_SKIP = 2
DEFAULT_CONF_THRESHOLD = 0.45
TRACKER_CONF = 0.15  # Low input conf so ByteTrack keeps track continuity
PREVIEW_MAX_FPS = 8.0
PREVIEW_JPEG_QUALITY = 70

# Phase 2 — walking corridor, distance zones, flicker filter, and anti-spam
CORRIDOR_MARGIN = 0.25       # Central 50% walking path (25% ignored each side)
CORRIDOR_OVERLAP_MIN = 0.25  # Min fraction of corridor width blocked if center is outside
AHEAD_RATIO = 0.30
CLOSE_RATIO = 0.55
CLOSE_BOTTOM_RATIO = 0.90
CLOSE_BOTTOM_MIN_HEIGHT = 0.40
CONFIRM_TICKS = 2            # Consecutive inference ticks required before speaking
CLOSE_COOLDOWN_SEC = 2.5
AHEAD_COOLDOWN_SEC = 5.0
GLOBAL_GAP_SEC = 1.0
SPEECH_ENABLED = True
TTS_SPEED = 1.0

# Standard COCO large walking obstacles (note: COCO has no "door" class).
OBSTACLE_CLASSES = frozenset(
    {
        "person",
        "bicycle",
        "car",
        "motorcycle",
        "bus",
        "truck",
        "bench",
        "chair",
        "couch",
        "potted plant",
        "bed",
        "dining table",
        "toilet",
        "refrigerator",
        "suitcase",
        "backpack",
    }
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
