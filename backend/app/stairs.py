from pathlib import Path

import numpy as np
from ultralytics import YOLO

from app.config import DEFAULT_IMGSZ, STAIRS_CONF_THRESHOLD
from app.detector import Detection


class StairsDetector:
    """Local fine-tuned YOLO11n stairs detector. Missing weights degrade safely."""

    def __init__(self, weights_path: Path) -> None:
        self._model = YOLO(str(weights_path)) if weights_path.is_file() else None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def detect(self, frame: np.ndarray, imgsz: int = DEFAULT_IMGSZ,
               conf_threshold: float = STAIRS_CONF_THRESHOLD) -> list[Detection]:
        if self._model is None:
            return []
        results = self._model.predict(source=frame, imgsz=imgsz, conf=conf_threshold,
                                      device="cpu", verbose=False)
        if not results or results[0].boxes is None or len(results[0].boxes) == 0:
            return []
        boxes = results[0].boxes
        return [Detection(label="stairs", confidence=float(conf),
                          bbox=[int(v) for v in bbox], track_id=None, source="stairs")
                for bbox, conf in zip(boxes.xyxy.int().tolist(), boxes.conf.tolist())]
