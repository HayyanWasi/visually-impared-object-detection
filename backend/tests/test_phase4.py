import numpy as np
from app.ocr import OcrReader

def test_sharpest_picks_detailed_frame():
    blank=np.zeros((100,100,3),dtype=np.uint8)
    detailed=blank.copy(); detailed[::2,::2]=255
    assert OcrReader.sharpest([blank,detailed]) is detailed

def test_empty_frames():
    assert OcrReader().read_frames([])==""
