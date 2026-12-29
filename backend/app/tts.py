import io
import shutil
import subprocess
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None  # type: ignore[assignment]

from piper_tts import PiperVoice, SynthesisConfig

from app.config import SPEECH_ENABLED, TTS_SPEED


@dataclass(slots=True, frozen=True)
class _SpeechItem:
    text: str
    priority: int
    speed: float


class PiperTTSWorker:
    """Non-blocking offline Piper TTS worker playing WAV bytes from memory."""

    def __init__(self, voice_path: Path, enabled: bool = SPEECH_ENABLED) -> None:
        if not voice_path.is_file():
            raise FileNotFoundError(f"Piper voice not found at {voice_path}")
        config_path = voice_path.with_suffix(voice_path.suffix + ".json")
        if not config_path.is_file():
            raise FileNotFoundError(f"Piper voice config not found at {config_path}")

        self._voice = PiperVoice.load(
            str(voice_path),
            config_path=str(config_path),
            use_cuda=False,
        )
        self.enabled = enabled
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._pending: _SpeechItem | None = None
        self._stopping = False
        self._thread = threading.Thread(
            target=self._loop, name="piper-tts", daemon=True
        )
        self._thread.start()

    def speak(
        self,
        text: str,
        priority: int = 1,
        speed: float = TTS_SPEED,
    ) -> None:
        if not self.enabled or not text.strip():
            return
        with self._wake:
            # Single pending slot: drop stale lower-priority phrase.
            if self._pending is None or priority >= self._pending.priority:
                self._pending = _SpeechItem(
                    text=text, priority=priority, speed=speed
                )
                self._wake.notify()

    def flush(self) -> None:
        """Clear any queued (not yet started) phrase immediately."""
        with self._wake:
            self._pending = None

    def close(self) -> None:
        with self._wake:
            self._pending = None
            self._stopping = True
            self._wake.notify()
        if self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def synthesize_bytes(self, text: str, speed: float = TTS_SPEED) -> bytes:
        clamped_speed = max(0.5, min(2.0, speed))
        syn_cfg = SynthesisConfig(length_scale=1.0 / clamped_speed)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            self._voice.synthesize_wav(text, wav_file, syn_config=syn_cfg)
        return buf.getvalue()

    def _loop(self) -> None:
        while True:
            with self._wake:
                while self._pending is None and not self._stopping:
                    self._wake.wait()
                if self._stopping:
                    return
                item = self._pending
                self._pending = None

            if item is None:
                continue
            try:
                wav_bytes = self.synthesize_bytes(item.text, item.speed)
                if wav_bytes:
                    if winsound is not None:
                        winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
                    else:
                        player = shutil.which("paplay") or shutil.which("aplay") or shutil.which("ffplay")
                        if player:
                            args = [player] + (["-nodisp", "-autoexit", "-loglevel", "quiet", "-"] if player.endswith("ffplay") else [])
                            subprocess.run(args, input=wav_bytes, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            except Exception as exc:
                print(f"[TTS] Playback error: {exc}")
