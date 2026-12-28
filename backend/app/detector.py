from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from app.config import (
    CORRIDOR_MARGIN,
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_IMGSZ,
    OBSTACLE_CLASSES,
    TRACKER_CONF,
)
from app.zones import Direction, Zone, corridor_bounds

# BGR colors for zone-coded preview overlays
_ZONE_COLORS: dict[str, tuple[int, int, int]] = {
    "quiet": (150, 150, 150),  # grey
    "ahead": (0, 180, 255),    # amber
    "close": (40, 40, 230),    # red
}


@dataclass(slots=True)
class Detection:
    label: str
    confidence: float
    bbox: list[int]  # [x1, y1, x2, y2]
    track_id: int | None  # In-memory only — never saved to SQLite
    source: str = "obstacle"
    zone: Zone = "quiet"
    direction: Direction = "center"

    def to_contract(self) -> dict:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "zone": self.zone,
            "source": self.source,
            "bbox": self.bbox,
        }


class ObstacleDetector:
    """CPU-only YOLO11n + ByteTrack obstacle detector (local weights only)."""

    def __init__(self, weights_path: Path) -> None:
        if not weights_path.is_file():
            raise FileNotFoundError(
                f"Local YOLO weights not found at {weights_path}"
            )
        self._model = YOLO(str(weights_path))
        self._names: dict[int, str] = self._model.names

    def track(
        self,
        frame: np.ndarray,
        imgsz: int = DEFAULT_IMGSZ,
        conf_threshold: float = DEFAULT_CONF_THRESHOLD,
    ) -> list[Detection]:
        results = self._model.track(
            source=frame,
            tracker="bytetrack.yaml",
            persist=True,
            imgsz=imgsz,
            conf=TRACKER_CONF,
            device="cpu",
            verbose=False,
        )
        if not results:
            return []

        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxy_list = boxes.xyxy.int().tolist()
        conf_list = boxes.conf.tolist()
        cls_list = boxes.cls.int().tolist()
        if boxes.is_track and boxes.id is not None:
            id_list: list[int | None] = boxes.id.int().tolist()
        else:
            id_list = [None] * len(xyxy_list)

        detections: list[Detection] = []
        for bbox, conf, cls_id, track_id in zip(
            xyxy_list, conf_list, cls_list, id_list
        ):
            if conf < conf_threshold:
                continue
            label = str(self._names.get(cls_id, cls_id))
            if label not in OBSTACLE_CLASSES:
                continue
            detections.append(
                Detection(
                    label=label,
                    confidence=float(conf),
                    bbox=[int(v) for v in bbox],
                    track_id=int(track_id) if track_id is not None else None,
                )
            )
        return detections

    def reset_tracker(self) -> None:
        predictor = getattr(self._model, "predictor", None)
        trackers = getattr(predictor, "trackers", None)
        if not trackers:
            return
        for tracker in trackers:
            if hasattr(tracker, "reset"):
                tracker.reset()

    @staticmethod
    def annotate(
        frame: np.ndarray,
        detections: list[Detection],
        corridor_margin: float = CORRIDOR_MARGIN,
    ) -> np.ndarray:
        canvas = frame.copy()
        h, w = canvas.shape[:2]

        # Subtle vertical walking-corridor guides (left/right side ignored)
        left, right = corridor_bounds(w, corridor_margin)
        lx, rx = int(left), int(right)
        line_color = (220, 220, 220)
        for y in range(0, h, 18):
            y_end = min(y + 9, h)
            cv2.line(canvas, (lx, y), (lx, y_end), line_color, 1, cv2.LINE_AA)
            cv2.line(canvas, (rx, y), (rx, y_end), line_color, 1, cv2.LINE_AA)

        for det in detections:
            x1, y1, x2, y2 = det.bbox
            color = _ZONE_COLORS.get(det.zone, (150, 150, 150))
            thickness = 2 if det.zone != "quiet" else 1
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, thickness)
            id_part = f" #{det.track_id}" if det.track_id is not None else ""
            text = f"{det.label}{id_part} {det.zone} {det.confidence:.2f}"
            y_text = max(20, y1 - 8)
            cv2.putText(
                canvas,
                text,
                (x1, y_text),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                color,
                2,
                cv2.LINE_AA,
            )
        return canvas
