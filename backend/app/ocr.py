import threading
import cv2
import numpy as np

class OcrReader:
    """Lazy EasyOCR CPU reader. Models download on first use, then offline."""
    def __init__(self):
        self._reader=None; self._lock=threading.Lock()
    @property
    def loaded(self): return self._reader is not None
    def _ensure(self):
        if self._reader is None:
            import easyocr
            self._reader=easyocr.Reader(["en"], gpu=False, verbose=False)
        return self._reader
    @staticmethod
    def sharpest(frames):
        return max(frames, key=lambda f: cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
    def read_frames(self, frames):
        if not frames: return ""
        frame=self.sharpest(frames)
        with self._lock:
            lines=self._ensure().readtext(frame, detail=0, paragraph=True)
        return " ".join(" ".join(str(x).split()) for x in lines if str(x).strip()).strip()
