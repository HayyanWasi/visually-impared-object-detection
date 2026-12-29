import { useEffect, useRef, useState } from "react";

const API_BASE = "";
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live`;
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
  const [source, setSource] = useState<"webcam" | "video_file" | "mobile">(window.matchMedia("(max-width: 720px)").matches ? "mobile" : "webcam");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const mobileTimer = useRef<number | null>(null);
  const mobileBusy = useRef(false);
  const sourceRef = useRef(source);
  const modeRef = useRef(mode);
  const recognitionRef = useRef<any>(null);
  const pressTimer = useRef<number | null>(null);
  modeRef.current = mode;
  sourceRef.current = source;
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
            if (sourceRef.current === "mobile") return;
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

  function speakMobile(text: string) {
    if (!text) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text); u.lang = "en-US"; u.rate = 1; if(sourceRef.current!=="mobile") callControl("/api/mode",{mode:"read"});  speechSynthesis.speak(u);
  }

  function captureMobileFrame(): string | null {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0) return null;
    const canvas = document.createElement("canvas");
    canvas.width = 416; canvas.height = 416;
    const side = Math.min(video.videoWidth, video.videoHeight);
    canvas.getContext("2d")?.drawImage(video, (video.videoWidth-side)/2, (video.videoHeight-side)/2, side, side, 0, 0, 416, 416);
    return canvas.toDataURL("image/jpeg", 0.55).split(",")[1];
  }

  async function sendMobileFrame() {
    if (mobileBusy.current) return;
    const jpeg_b64 = captureMobileFrame();
    if (!jpeg_b64) return;
    mobileBusy.current = true;
    try {
      const ctrl = new AbortController(); const timer = window.setTimeout(() => ctrl.abort(), 4000);
      const res = await fetch(`${API_BASE}/api/mobile/frame`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jpeg_b64, mode: modeRef.current === "read" ? "read" : "walk" }), signal: ctrl.signal });
      window.clearTimeout(timer);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? `HTTP ${res.status}`);
      setDetections(data.detections ?? []); setOcrStatus(`Mobile live: ${(data.detections ?? []).map((d:any)=>`${d.label} ${Math.round(d.confidence*100)}% ${d.zone}`).join(", ") || "no objects"}`); setError(null);
      if (data.alert) { setOcrStatus(""); speakMobile(data.alert); setLatestAlert({ type: "alert", ts: new Date().toISOString(), id: null, session_id: null, source: "obstacle", label: "mobile", zone: "close", spoken_text: data.alert }); }
    } catch (err) { setError(err instanceof Error ? err.message : "Mobile frame failed"); }
    finally { mobileBusy.current = false; }
  }

  async function startMobile() {
    setError(null); setFrameSrc(null); setDetections([]);
    fetch(`${API_BASE}/api/session/stop`, { method: "POST" }).catch(() => {});
    try {
      let stream: MediaStream;
      try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false }); }
      catch { stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false }); }
      streamRef.current = stream;
      if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); }
      setRunning(true); setMode("walk"); speakMobile("Mobile camera started");
      sendMobileFrame(); mobileTimer.current = window.setInterval(sendMobileFrame, 180);
    } catch (err) { setError(`Mobile camera failed: ${err instanceof Error ? err.name + " " + err.message : "unknown"}. Open tunnel link in Chrome, allow camera.`); }
  }

  function stopMobile() {
    if (mobileTimer.current) window.clearInterval(mobileTimer.current);
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null; setRunning(false); setMode("idle"); setFrameSrc(null); setDetections([]);
  }

  async function readMobileText() {
    const jpeg_b64 = captureMobileFrame();
    if (!jpeg_b64) { setError("Start mobile camera first"); return; }
    setBusy(true); setOcrStatus("processing");
    try {
      const res = await fetch(`${API_BASE}/api/mobile/ocr`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jpeg_b64, mode: "read" }) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? `HTTP ${res.status}`);
      setOcrText(data.extracted_text ?? ""); setOcrStatus(data.status ?? "done");
      speakMobile(data.extracted_text || "No text found");
    } catch (err) { setError(err instanceof Error ? err.message : "OCR failed"); }
    finally { setBusy(false); }
  }



  const navRef = useRef<{steps:any[];index:number;dest:any;watch:number|null}>({steps:[],index:0,dest:null,watch:null});
  function distanceMeters(a:any,b:any){ const R=6371000,dLat=(b.lat-a.lat)*Math.PI/180,dLon=(b.lon-a.lon)*Math.PI/180; const x=Math.sin(dLat/2)**2+Math.cos(a.lat*Math.PI/180)*Math.cos(b.lat*Math.PI/180)*Math.sin(dLon/2)**2; return 2*R*Math.asin(Math.sqrt(x)); }
  async function navigateTo(place:string){
    speakMobile(`Finding ${place}`);
    const geo=await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(place)}`).then(r=>r.json());
    if(!geo[0]){ speakMobile("Place not found"); return; }
    const dest={lat:Number(geo[0].lat),lon:Number(geo[0].lon),name:geo[0].display_name};
    navigator.geolocation.getCurrentPosition(async pos=>{
      const start={lat:pos.coords.latitude,lon:pos.coords.longitude};
      const route=await fetch(`https://router.project-osrm.org/route/v1/foot/${start.lon},${start.lat};${dest.lon},${dest.lat}?steps=true&overview=false`).then(r=>r.json());
      const steps=route.routes?.[0]?.legs?.[0]?.steps ?? [];
      navRef.current={steps,index:0,dest,watch:null};
      speakMobile(`Navigation started to ${place}. ${steps[0]?.maneuver?.instruction ?? "Follow route"}`);
      navRef.current.watch=navigator.geolocation.watchPosition(p2=>{
        const here={lat:p2.coords.latitude,lon:p2.coords.longitude};
        const step=navRef.current.steps[navRef.current.index];
        if(distanceMeters(here,dest)<30){ speakMobile("You have arrived"); if(navRef.current.watch!==null) navigator.geolocation.clearWatch(navRef.current.watch); return; }
        if(step){ const target={lat:step.maneuver.location[1],lon:step.maneuver.location[0]}; const d=distanceMeters(here,target);
          if(d<25){ navRef.current.index++; const next=navRef.current.steps[navRef.current.index]; if(next) speakMobile(next.maneuver.instruction); }
          else if(d>150 && navRef.current.index>0){ speakMobile("You may be going wrong way. Recalculating"); navigateTo(place); }
        }
      },()=>speakMobile("GPS permission denied"),{enableHighAccuracy:true});
    },()=>speakMobile("GPS permission denied"),{enableHighAccuracy:true});
  }


  function whereAmI(){
    navigator.geolocation.getCurrentPosition(async pos=>{
      const {latitude:lat,longitude:lon}=pos.coords;
      const data=await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lon}`).then(r=>r.json()).catch(()=>null);
      speakMobile(data?.display_name ? `You are near ${data.display_name}` : "Location found, place name unavailable");
    },()=>speakMobile("GPS permission denied"),{enableHighAccuracy:true});
  }


  function sos(){ navigator.geolocation.getCurrentPosition(pos=>{ const url=`https://maps.google.com/?q=${pos.coords.latitude},${pos.coords.longitude}`; speakMobile("SOS location ready to share"); navigator.share?.({title:"SOS location",text:`I need help. My location: ${url}`,url}).catch(()=>{}); },()=>speakMobile("GPS denied")); }
  function savePlace(name:string){ navigator.geolocation.getCurrentPosition(pos=>{ localStorage.setItem(`place:${name}`,JSON.stringify({lat:pos.coords.latitude,lon:pos.coords.longitude})); speakMobile(`${name} saved`); }); }
  function describeScene(){ speakMobile(detections.length?`I see ${detections.map(d=>`${d.label} ${d.zone} ${d.direction}`).join(", ")}`:"I do not see clear objects. Move camera slowly left and right"); }

  function startVoiceCommands() {
    const Rec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Rec) { setError("Voice commands need Chrome speech recognition"); return; }
    const rec = new Rec(); rec.continuous = true; rec.interimResults = true; rec.maxAlternatives = 3; rec.lang = "en-US";
    rec.onresult = (event: any) => {
      const text = Array.from(event.results).slice(-2).map((r:any)=>r[0].transcript).join(" ").toLowerCase(); if(!/read|walk|stop|start/.test(text)) return;
      setOcrStatus(`Heard: ${text}`);
      if(text.includes("sos")||text.includes("help me")){ sos(); } else if(text.includes("save home")){ savePlace("home"); } else if(text.includes("save university")){ savePlace("university"); } else if(text.includes("describe")){ describeScene(); } else if(text.includes("where am i")||text.includes("my location")||text.includes("detect my location")){ whereAmI(); } else if(text.includes("nearby objects")||text.includes("what is around")){ speakMobile(detections.length?`Nearby: ${detections.map(d=>d.label).join(", ")}`:"No objects detected nearby"); } else if(true){const go=text.match(/(?:go to|navigate to|take me to|i want to go to|i want to go|want to go to|want to go) (.+)/); if(go){ navigateTo(go[1].trim().replace(/^the /,"") + " Karachi Pakistan"); } else if (text.includes("read")) { setMode("read"); sourceRef.current === "mobile" ? readMobileText() : callControl("/api/ocr/read", { resume_walk: true }); }
      else if (text.includes("walk")) { setMode("walk"); if(sourceRef.current!=="mobile") callControl("/api/mode",{mode:"walk"}); speakMobile("Walk mode, alerts on"); }
      else if (text.includes("stop")) { sourceRef.current === "mobile" ? stopMobile() : callControl("/api/session/stop"); }
      else if (text.includes("start")) { sourceRef.current === "mobile" ? startMobile() : callControl("/api/session/start", { source: "webcam" }); } }
    };
    rec.onspeechstart = () => { speechSynthesis.cancel(); if(sourceRef.current!=="mobile") callControl("/api/mode",{mode:"read"}); };
    rec.onend = () => { window.setTimeout(()=>{ try { rec.start(); } catch {} },300); }; rec.onerror = () => { window.setTimeout(()=>{ try { rec.start(); } catch {} },500); };
    recognitionRef.current = rec;
    try { rec.start(); if(sourceRef.current!=="mobile") callControl("/api/mode",{mode:"read"}); setMode("read"); speakMobile("Voice commands on. Alerts paused. Say go to place name, walk mode, read text, or stop"); } catch {}
  }

  return (
    <main className="app" onClick={(e)=>{ if(!recognitionRef.current) startVoiceCommands(); else if(source==="mobile" && running && (e.target as HTMLElement).tagName==="VIDEO") readMobileText(); }} onTouchStart={()=>{ pressTimer.current=window.setTimeout(()=>{ if(source==="mobile"&&running) stopMobile(); },1200); }} onTouchEnd={()=>{ if(pressTimer.current) window.clearTimeout(pressTimer.current); }}>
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
          onClick={() => source === "mobile" ? startMobile() : callControl("/api/session/start", source === "video_file" ? { source, video_name: videoName } : { source })}
          disabled={busy || running || (source !== "mobile" && !wsConnected)}
        >
          Start
        </button>
        <select value={source} onChange={e => setSource(e.target.value as "webcam" | "video_file" | "mobile")} disabled={running}>
          <option value="webcam">Webcam</option>
          <option value="video_file">Backup Video</option>
          <option value="mobile">Mobile Camera</option>
        </select>
        {source === "video_file" && (
          <select value={videoName} onChange={e => setVideoName(e.target.value)} disabled={running}>
            {videos.length === 0 && <option value="">No videos in test_videos</option>}
            {videos.map(v => <option key={v} value={v}>{v}</option>)}
          </select>
        )}
        <button type="button" onClick={startVoiceCommands}>Voice Commands</button>
        <button type="button" onClick={() => source === "mobile" ? setMode(mode === "read" ? "walk" : "read") : callControl("/api/mode", { mode: mode === "read" ? "walk" : "read" })} disabled={busy || !running}>
          {mode === "read" ? "Walk Mode" : "Read Mode"}
        </button>
        <button type="button" onClick={() => source === "mobile" ? readMobileText() : callControl("/api/ocr/read", { resume_walk: true })} disabled={busy || !running}>
          Read Text
        </button>
        <button
          type="button"
          className="btn-stop"
          onClick={() => source === "mobile" ? stopMobile() : callControl("/api/session/stop")}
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

      <video ref={videoRef} playsInline muted style={{ display: source === "mobile" && running ? "block" : "none", width: "100%", borderRadius: 12 }} />
      {error && <p className="error">Error: {error}</p>}
      {(ocrStatus || ocrText) && <p className="alert-banner">{ocrStatus} {ocrText}</p>}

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

      {source !== "mobile" && <section className="stage">
        {frameSrc ? (
          <img src={frameSrc} alt="Live webcam detection preview" />
        ) : (
          <p className="placeholder">
            {running
              ? "Waiting for first camera frame..."
              : "Click “Start” to test YOLO11n + ByteTrack + Piper TTS."}
          </p>
        )}
      </section>}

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

