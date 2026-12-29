# Phase 3 — Stairs Warning

Goal: warn "Stairs ahead/close" only. No step guidance.

- Train: fine-tune yolo11n.pt on Roboflow stairs-detection-omdhg (5,914 images, class stairs) on Kaggle/Colab GPU, brightness/contrast/HSV jitter, no vertical flip.
- Weights: backend/models/stairs.pt (gitignored). Missing weights: health models.stairs=false, obstacle mode still runs.
- Backend: app/stairs.py, looping video_file source, GET /api/videos, stairs detections use zones/cooldown priority stairs > close > ahead.
- Test: held-out 15-20s real stairs video in backend/test_videos/, then real stairs webcam test. Merge only after physical pass.
