from pathlib import Path
import numpy as np
from ultralytics import YOLO
from app.config import DEFAULT_IMGSZ
from app.detector import Detection
KEEP={"crosswalk","green_light","red_light","pole","blind_road","roadblock","reflective_cone","warning_column","sign","tree","ashcan","fire_hydrant","door","pothole"}
class SafetyDetector:
    def __init__(self,weights_path:Path):
        self._model=YOLO(str(weights_path)) if weights_path.is_file() else None
    @property
    def loaded(self): return self._model is not None
    def detect(self,frame:np.ndarray,imgsz:int=DEFAULT_IMGSZ,conf_threshold:float=0.35):
        if self._model is None: return []
        r=self._model.predict(source=frame,imgsz=imgsz,conf=conf_threshold,device="cpu",verbose=False)
        if not r or r[0].boxes is None: return []
        names=r[0].names; out=[]
        for bbox,conf,cls in zip(r[0].boxes.xyxy.int().tolist(),r[0].boxes.conf.tolist(),r[0].boxes.cls.int().tolist()):
            label=names.get(int(cls),str(cls))
            if label in KEEP: out.append(Detection(label=label.replace('_',' '),confidence=float(conf),bbox=[int(v) for v in bbox],track_id=None,source="safety"))
        return out
