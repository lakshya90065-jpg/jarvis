"""Kyutai Pocket TTS engine + optional Speech-to-Text listener for JARVIS."""

from __future__ import annotations

import io
import platform
import queue
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

import httpx

PREMADE_VOICES = [
    "alba",
    "marius",
    "javert",
    "jean",
    "fantine",
    "cosette",
    "eponine",
    "azelma",
]


class PocketTTSEngine:
    """Non-blocking CPU-friendly TTS powered by kyutai-labs/pocket-tts with Windows SAPI fallback."""

    def __init__(
        self,
        voice_name: str = "alba",
        enabled: bool = True,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.voice_name = voice_name
        self.enabled = enabled
        self.status_callback = status_callback
        self._model = None
        self._voice_states: dict[str, object] = {}
        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._available: Optional[bool] = None
        self._last_error: str = ""

    def _emit_status(self, msg: str) -> None:
        if self.status_callback:
            try:
                self.status_callback(msg)
            except Exception:
                pass

    def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import pocket_tts  # noqa: F401

            self._available = True
        except Exception as exc:
            self._available = False
            self._last_error = str(exc)
        return self._available

    def _ensure_loaded(self) -> None:
        with self._lock:
            if self._model is None:
                from pocket_tts import TTSModel

                self._emit_status("Loading Pocket-TTS model (first run may download weights)...")
                self._model = TTSModel.load_model()
            if self.voice_name not in self._voice_states:
                self._voice_states[self.voice_name] = (
                    self._model.get_state_for_audio_prompt(self.voice_name)
                )

    def set_voice(self, voice_name: str) -> None:
        self.voice_name = voice_name

    def start(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._run_loop, daemon=True)
            self._worker.start()

    def _run_loop(self) -> None:
        while True:
            text = self._queue.get()
            if text is None:
                break
            try:
                self.speak_blocking(text)
            except Exception as exc:
                self._last_error = str(exc)
                self._emit_status(f"Voice error: {exc}")
            finally:
                self._queue.task_done()

    def speak(self, text: str) -> None:
        """Queue text to be spoken asynchronously."""
        if not self.enabled or not text.strip():
            return
        self.start()
        clean = self._clean_for_speech(text)
        if clean:
            self._queue.put(clean)

    @staticmethod
    def _clean_for_speech(text: str) -> str:
        import re

        cleaned = re.sub(r"```[\s\S]*?```", " [code block] ", text)
        cleaned = re.sub(r"[`*_#>\[\]]", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if len(cleaned) > 600:
            cleaned = cleaned[:600].rsplit(" ", 1)[0] + "..."
        return cleaned

    @staticmethod
    def _speak_windows_sapi(text: str) -> bool:
        """Fallback to built-in Windows speech synthesizer (zero downloads required)."""
        if platform.system() != "Windows":
            return False
        import subprocess

        safe_text = text.replace("'", "''").replace("\n", " ")
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Speak('{safe_text}')"
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                timeout=30,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True
        except Exception:
            return False

    def speak_blocking(self, text: str) -> None:
        """Synthesize and play audio using pocket-tts, falling back to Windows SAPI if needed."""
        if not self.enabled or not text.strip():
            return

        if not self.is_available():
            self._emit_status(
                f"Pocket-TTS unavailable ({self._last_error or 'not installed'}); using fallback voice."
            )
            self._speak_windows_sapi(text)
            return

        try:
            self._ensure_loaded()
            assert self._model is not None
            state = self._voice_states[self.voice_name]
            audio_tensor = self._model.generate_audio(state, text)
            audio_np = audio_tensor.detach().cpu().numpy()
            sample_rate = getattr(self._model, "sample_rate", 24000)
        except Exception as exc:
            self._last_error = str(exc)
            self._emit_status(f"Pocket-TTS error: {exc} — using Windows voice fallback.")
            self._speak_windows_sapi(text)
            return

        try:
            import sounddevice as sd

            sd.play(audio_np, samplerate=sample_rate, blocking=True)
        except Exception as exc:
            self._last_error = str(exc)
            if platform.system() == "Windows":
                import numpy as np
                import scipy.io.wavfile
                import winsound

                # winsound requires 16-bit PCM WAV (float32 plays silently on Windows!)
                pcm16 = np.clip(audio_np * 32767.0, -32768, 32767).astype(np.int16)
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp_path = tmp.name
                try:
                    scipy.io.wavfile.write(tmp_path, sample_rate, pcm16)
                    winsound.PlaySound(tmp_path, winsound.SND_FILENAME)
                finally:
                    Path(tmp_path).unlink(missing_ok=True)
            else:
                self._emit_status(f"Audio playback error: {exc}")

    def save_wav(self, text: str, output_path: str) -> Path:
        """Generate speech and save to a .wav file."""
        import scipy.io.wavfile

        self._ensure_loaded()
        assert self._model is not None
        state = self._voice_states[self.voice_name]
        audio_tensor = self._model.generate_audio(state, text)
        audio_np = audio_tensor.detach().cpu().numpy()
        sample_rate = getattr(self._model, "sample_rate", 24000)
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        scipy.io.wavfile.write(str(out), sample_rate, audio_np)
        return out

    def stop(self) -> None:
        if self._worker and self._worker.is_alive():
            self._queue.put(None)


class VoiceListener:
    """Microphone Speech-to-Text using sounddevice (no PyAudio needed) + Whisper/Google."""

    def __init__(self, groq_key: str = "", openai_key: str = "") -> None:
        self.groq_key = groq_key
        self.openai_key = openai_key

    @staticmethod
    def _record_wav_sounddevice(
        sample_rate: int = 16000,
        max_seconds: float = 10.0,
        silence_seconds: float = 1.4,
        silence_threshold: float = 0.012,
    ) -> bytes:
        """Record mono 16-bit PCM WAV from default mic using sounddevice (no PyAudio required)."""
        import wave

        import numpy as np
        import sounddevice as sd

        chunk_dur = 0.1
        chunk_frames = int(sample_rate * chunk_dur)
        max_chunks = max(1, int(max_seconds / chunk_dur))
        silence_chunks_limit = max(1, int(silence_seconds / chunk_dur))

        chunks = []
        heard_speech = False
        silent_chunks = 0

        with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32") as stream:
            for _ in range(max_chunks):
                data, _overflow = stream.read(chunk_frames)
                chunks.append(data.copy())
                rms = float(np.sqrt(np.mean(np.square(data))))
                if rms > silence_threshold:
                    heard_speech = True
                    silent_chunks = 0
                elif heard_speech:
                    silent_chunks += 1
                    if silent_chunks >= silence_chunks_limit:
                        break

        if not chunks:
            return b""

        audio = np.concatenate(chunks, axis=0).flatten()
        pcm16 = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()

    def listen_once(self, timeout: int = 5, phrase_time_limit: int = 12) -> str:
        wav_bytes = b""
        sample_rate = 16000
        sd_error: Optional[Exception] = None

        # Preferred path: sounddevice (works on Windows/macOS/Linux without PyAudio)
        try:
            wav_bytes = self._record_wav_sounddevice(
                sample_rate=sample_rate,
                max_seconds=float(phrase_time_limit),
            )
        except Exception as exc:
            sd_error = exc

        # Fallback path: SpeechRecognition + PyAudio if installed
        if not wav_bytes:
            try:
                import speech_recognition as sr

                rec = sr.Recognizer()
                with sr.Microphone() as source:
                    rec.adjust_for_ambient_noise(source, duration=0.4)
                    audio = rec.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
                wav_bytes = audio.get_wav_data()
            except Exception as mic_exc:
                if sd_error is not None:
                    raise RuntimeError(
                        f"Could not access microphone via sounddevice ({sd_error}) "
                        f"or PyAudio ({mic_exc}). Check your microphone permissions and input device."
                    ) from mic_exc
                raise

        if self.groq_key:
            return self._transcribe_whisper(
                wav_bytes,
                "https://api.groq.com/openai/v1/audio/transcriptions",
                self.groq_key,
                "whisper-large-v3-turbo",
            )
        if self.openai_key:
            return self._transcribe_whisper(
                wav_bytes,
                "https://api.openai.com/v1/audio/transcriptions",
                self.openai_key,
                "whisper-1",
            )

        import speech_recognition as sr

        rec = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(wav_bytes)) as src:
            audio_data = rec.record(src)
        return rec.recognize_google(audio_data)

    @staticmethod
    def _transcribe_whisper(wav_bytes: bytes, url: str, api_key: str, model: str) -> str:
        files = {"file": ("speech.wav", io.BytesIO(wav_bytes), "audio/wav")}
        data = {"model": model}
        headers = {"Authorization": f"Bearer {api_key}"}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, data=data, files=files)
            resp.raise_for_status()
            return resp.json().get("text", "").strip()
