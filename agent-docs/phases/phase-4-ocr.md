# Phase 4 — OCR Read Mode

EasyOCR English CPU, lazy-loaded on first read. Grab 5 frames, pick sharpest by Laplacian variance, join lines, speak with Piper. Read mode pauses obstacle/stairs alerts and flushes queued speech. No image bytes saved or returned. Endpoints: POST /api/mode, POST /api/ocr/read. Test printed page before webcam, merge only after physical pass.
