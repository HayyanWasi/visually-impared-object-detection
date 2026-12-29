from app import db

def test_db_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    sid = db.create_session("webcam")
    assert db.log_event(sid, "obstacle", "chair", "close", "Chair close")
    assert db.log_ocr(sid, "Room 204", 100, True)
    assert db.list_rows("event_logs")[0]["spoken_text"] == "Chair close"
    assert db.list_rows("ocr_history")[0]["spoken"] is True
    assert db.get_settings()["speech_enabled"] is True
