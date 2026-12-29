# Offline Visual Assistant

Local visual assistant for visually impaired users. It detects obstacles, stairs, crosswalks, traffic lights, poles, roadblocks, doors and potholes, reads printed text, and speaks alerts.

## Features
- Obstacle detection with YOLO11n + ByteTrack
- Stairs warning model
- Safety model: crosswalk, red/green light, pole, blind road, roadblock, cone, sign, tree
- Door + pothole model
- EasyOCR Read Text mode
- Piper text to speech
- SQLite sessions, spoken alerts and OCR history
- Mobile camera through Cloudflare tunnel
- Voice commands: start, stop, read text, walk mode, where am I, nearby objects, describe, SOS, save home/university, go to a place
- GPS navigation, where am I and nearby place voice

## Run
Backend:
```bash
cd backend
uv venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Frontend:
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Mobile tunnel:
```bash
~/bin/cloudflared tunnel --protocol http2 --url http://127.0.0.1:5173
```

## Models
Place model files in `backend/models/` locally. Model files are not committed.
- `yolo11n.pt`
- `stairs.pt`
- `safety.pt`
- `door-pothole.pt`
- Piper voice `en_US-lessac-medium.onnx` and `.onnx.json`

## Honest limits
Detection and OCR run on the laptop backend. Phone camera and voice work through the tunnel, so laptop, backend, frontend and tunnel must stay on. Voice recognition, GPS and maps need internet and permissions. This is an assistive aid, not a replacement for a cane, guide dog or sighted help, especially at road crossings.
