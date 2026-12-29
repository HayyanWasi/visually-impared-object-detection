import { useEffect, useRef, useState } from "react";

const API_BASE = "http://127.0.0.1:8000";
const WS_URL = "ws://127.0.0.1:8000/ws/live";
const MAX_RECENT_ALERTS = 8;

type Zone = "quiet" | "ahead" | "close";

interface Detection {
  label: string;
  confidence: number;
  zone: Zone;
  source: "obstacle" | "stairs";
  bbox: [number, number, number, number];
}

interface StatusMessage {
  type: "status";
  ts: string;
  running: boolean;
  mode: "idle" | "walk" | "read";
  source: "webcam" | "video_file";
  session_id: number | null;
  error: string | null;
}

interface FrameMessage {
  type: "frame";
  ts: string;
  mode: "walk" | "read";
  fps: number;
  jpeg_b64: string;
  detections: Detection[];
}

interface AlertMessage {
  type: "alert";
  ts: string;
  id: number | null;
  session_id: number | null;
  source: "obstacle" | "stairs";
  label: string;
  zone: "ahead" | "close";
  spoken_text: string;
}

interface OcrMessage { type: "ocr"; status: string; extracted_text?: string; }
type WsMessage = StatusMessage | FrameMessage | AlertMessage | OcrMessage;

export default function App() {
  const [wsConnected, setWsConnected] = useState(false);
  const [running, setRunning] = useState(false);
  const [mode, setMode] = useState<"idle" | "walk" | "read">("idle");
  const [fps, setFps] = useState(0);
  const [frameSrc, setFrameSrc] = useState<string | null>(null);
  const [detections, setDetections] = useState<Detection[]>([]);
  const [latestAlert, setLatestAlert] = useState<AlertMessage | null>(null);
  const [recentAlerts, setRecentAlerts] = useState<AlertMessage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<"webcam" | "video_file">("webcam");
  const [videos, setVideos] = useState<string[]>([]);
  const [videoName, setVideoName] = useState("");
  const [ocrText, setOcrText] = useState("");
  const [ocrStatus, setOcrStatus] = useState("");
  const [history, setHistory] = useState<{sessions:any[];events:any[];ocr:any[]}>({sessions:[],events:[],ocr:[]});
  const retryTimer = useRef<number | null>(null);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;

    function connect() {
      if (closed) return;
      socket = new WebSocket(WS_URL);

      socket.onopen = () => {
        if (closed) return;
        setWsConnected(true);
        setError(null);
      };

      socket.onmessage = (event) => {
        if (closed) return;
        try {
          const msg = JSON.parse(event.data) as WsMessage;
          if (msg.type === "status") {
            setRunning(msg.running);
            setMode(msg.mode);
            if (!msg.running) {
              setFrameSrc(null);
              setDetections([]);
              setFps(0);
            }
            if (msg.error) setError(msg.error);
          } else if (msg.type === "frame") {
            setRunning(true);
            setMode(msg.mode);
            setFps(msg.fps);
            setFrameSrc(`data:image/jpeg;base64,${msg.jpeg_b64}`);
            setDetections(msg.detections);
          } else if (msg.type === "ocr") {
            setOcrStatus(msg.status);
            if (msg.extracted_text) setOcrText(msg.extracted_text);
          } else if (msg.type === "alert") {
            setLatestAlert(msg);
            setRecentAlerts((prev) =>
              [msg, ...prev].slice(0, MAX_RECENT_ALERTS),
            );
          }
        } catch {
          setError("Received invalid message from backend.");
        }
      };

      socket.onclose = () => {
        if (closed) return;
        setWsConnected(false);
        setRunning(false);
        retryTimer.current = window.setTimeout(connect, 2000);
      };

      socket.onerror = () => {
        socket?.close();
      };
    }

    connect();

    return () => {
      closed = true;
      if (retryTimer.current !== null) window.clearTimeout(retryTimer.current);
      socket?.close();
    };
  }, []);

  useEffect(() => {
    fetch(`${API_BASE}/api/videos`).then(r => r.json()).then(d => { setVideos(d.items ?? []); if (d.items?.[0]) setVideoName(d.items[0]); }).catch(() => {});
  }, []);

  async function loadHistory() {
    const [a,b,c] = await Promise.all([
      fetch(`${API_BASE}/api/sessions?limit=10`).then(r=>r.json()).catch(()=>({items:[]})),
      fetch(`${API_BASE}/api/events?limit=20`).then(r=>r.json()).catch(()=>({items:[]})),
      fetch(`${API_BASE}/api/ocr/history?limit=20`).then(r=>r.json()).catch(()=>({items:[]})),
    ]);
    setHistory({sessions:a.items??[],events:b.items??[],ocr:c.items??[]});
  }
  useEffect(()=>{ loadHistory(); },[]);

  async function callControl(path: string, body?: object) {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = (await res.json()) as { detail?: string; extracted_text?: string; status?: string };
      if (!res.ok) {
        throw new Error(data.detail ?? `HTTP ${res.status}`);
      }
      if (data.extracted_text !== undefined) { setOcrText(data.extracted_text); setOcrStatus(data.status ?? "done"); }
      if (path === "/api/session/start") {
        setLatestAlert(null);
        setRecentAlerts([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="app">
      <header>
        <h1>Offline Visual Assistant — Test UI</h1>
        <p className="note">
          Local test view for grading and debugging only (no AI runs in the
          browser). Dashed lines mark the central 50% walking path.
        </p>
      </header>

      <div className="controls">
        <button
          type="button"
          className="btn-start"
          onClick={() => callControl("/api/session/start", source === "video_file" ? { source, video_name: videoName } : { source })}
          disabled={busy || !wsConnected || running}
        >
          Start
        </button>
        <select value={source} onChange={e => setSource(e.target.value as "webcam" | "video_file")} disabled={running}>
          <option value="webcam">Webcam</option>
          <option value="video_file">Backup Video</option>
        </select>
        {source === "video_file" && (
          <select value={videoName} onChange={e => setVideoName(e.target.value)} disabled={running}>
            {videos.length === 0 && <option value="">No videos in test_videos</option>}
            {videos.map(v => <option key={v} value={v}>{v}</option>)}
          </select>
        )}
        <button type="button" onClick={() => callControl("/api/mode", { mode: mode === "read" ? "walk" : "read" })} disabled={busy || !running}>
          {mode === "read" ? "Walk Mode" : "Read Mode"}
        </button>
        <button type="button" onClick={() => callControl("/api/ocr/read", { resume_walk: true })} disabled={busy || !running}>
          Read Text
        </button>
        <button
          type="button"
          className="btn-stop"
          onClick={() => callControl("/api/session/stop")}
          disabled={busy || !running}
        >
          Stop
        </button>

        <div className="status-bar">
          <span className={`pill ${wsConnected ? "pill-ok" : "pill-err"}`}>
            Backend: {wsConnected ? "Connected" : "Disconnected"}
          </span>
          <span className={`pill ${running ? "pill-ok" : "pill-warn"}`}>
            Mode: {mode}
          </span>
          <span className="pill">FPS: {fps.toFixed(1)}</span>
          <span className="pill">Objects: {detections.length}</span>
        </div>
      </div>

      {error && <p className="error">Error: {error}</p>}
      {(ocrStatus || ocrText) && <p className="note">OCR {ocrStatus}: {ocrText || "No text yet"}</p>}

      <section
        className={`alert-banner ${latestAlert ? `zone-${latestAlert.zone}` : ""}`}
        aria-live="polite"
      >
        <span className="alert-label">Latest Spoken Alert:</span>{" "}
        <strong>
          {latestAlert
            ? latestAlert.spoken_text
            : running
              ? "Path clear (silent)"
              : "—"}
        </strong>
        {latestAlert && (
          <span className="alert-meta">
            {latestAlert.zone.toUpperCase()} ·{" "}
            {new Date(latestAlert.ts).toLocaleTimeString()}
          </span>
        )}
      </section>

      <section className="stage">
        {frameSrc ? (
          <img src={frameSrc} alt="Live webcam detection preview" />
        ) : (
          <p className="placeholder">
            {running
              ? "Waiting for first camera frame..."
              : "Click “Start” to test YOLO11n + ByteTrack + Piper TTS."}
          </p>
        )}
      </section>

      <div className="panels">
        <section className="panel">
          <h2>Live Detections</h2>
          {detections.length === 0 ? (
            <p className="note">
              {running ? "No obstacles detected." : "Camera stopped."}
            </p>
          ) : (
            <ul className="det-list">
              {detections.map((d, i) => (
                <li key={`${d.label}-${i}`}>
                  <span className={`zone-tag zone-${d.zone}`}>{d.zone}</span>{" "}
                  {d.label} — {(d.confidence * 100).toFixed(1)}%
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel">
          <h2>Recent Spoken Alerts (session only)</h2>
          {recentAlerts.length === 0 ? (
            <p className="note">No spoken alerts yet.</p>
          ) : (
            <ul className="det-list">
              {recentAlerts.map((a, i) => (
                <li key={`${a.ts}-${i}`}>
                  <span className={`zone-tag zone-${a.zone}`}>{a.zone}</span>{" "}
                  “{a.spoken_text}”{" "}
                  <span className="note">
                    {new Date(a.ts).toLocaleTimeString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <section className="note">
        <h2>History</h2>
        <button type="button" onClick={loadHistory}>Refresh History</button>
        <h3>Sessions</h3>{history.sessions.map((x:any)=><p key={x.id}>#{x.id} {x.source} {x.started_at} {x.ended_at ?? "running"}</p>)}
        <h3>Spoken Alerts</h3>{history.events.map((x:any)=><p key={x.id}>{x.ts} {x.spoken_text}</p>)}
        <h3>OCR Reads</h3>{history.ocr.map((x:any)=><p key={x.id}>{x.ts} {x.extracted_text || "(empty)"}</p>)}
      </section>
    </main>
  );
}
