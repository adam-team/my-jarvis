"""Piper TTS backend — local, fast, with Russian and Kazakh voices.

Added locally (not part of upstream OpenJarvis).

Voice IDs:
  * ``auto`` (default) — picks a voice per text chunk:
      - Kazakh-specific letters (ә ғ қ ң ө ұ ү һ і) -> Kazakh Piper voice
      - other Cyrillic                             -> Russian Piper voice
      - anything else (English)                    -> Kokoro British voice
  * any Piper voice name, e.g. ``ru_RU-dmitri-medium`` or ``kk_KZ-issai-high``.

Voices are ``.onnx`` + ``.onnx.json`` files in ``~/.openjarvis/voices/piper``
(override with ``OPENJARVIS_PIPER_DIR``). Download more with:
  python -m piper.download_voices <voice> --download-dir ~/.openjarvis/voices/piper

Environment overrides for ``auto``:
  OPENJARVIS_PIPER_RU   (default ru_RU-dmitri-medium)
  OPENJARVIS_PIPER_KK   (default kk_KZ-issai-high)
  OPENJARVIS_PIPER_EN   (default kokoro:bm_george; or a Piper voice name)
"""

from __future__ import annotations

import io
import logging
import os
import re
import threading
import wave
from pathlib import Path
from typing import Any, Dict, List

from openjarvis.core.registry import TTSRegistry
from openjarvis.speech.tts import TTSBackend, TTSResult

logger = logging.getLogger(__name__)

_KAZAKH_LETTERS = re.compile(r"[әғқңөұүһіӘҒҚҢӨҰҮҺІ]")
_CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def _voice_dir() -> Path:
    env = os.environ.get("OPENJARVIS_PIPER_DIR")
    if env:
        return Path(env).expanduser()
    home = os.environ.get("OPENJARVIS_HOME") or "~/.openjarvis"
    return Path(home).expanduser() / "voices" / "piper"


def detect_language(text: str) -> str:
    """Return 'kk', 'ru' or 'en' based on the script of *text*."""
    if _KAZAKH_LETTERS.search(text):
        return "kk"
    if _CYRILLIC.search(text):
        return "ru"
    return "en"


@TTSRegistry.register("piper")
class PiperTTSBackend(TTSBackend):
    """Piper TTS with automatic ru/kk/en voice selection."""

    backend_id = "piper"

    def __init__(self, **_: Any) -> None:
        self._dir = _voice_dir()
        self._voices: Dict[str, Any] = {}
        self._lock = threading.RLock()
        self._kokoro: Any = None
        self._auto = {
            "ru": os.environ.get("OPENJARVIS_PIPER_RU", "ru_RU-dmitri-medium"),
            "kk": os.environ.get("OPENJARVIS_PIPER_KK", "kk_KZ-issai-high"),
            "en": os.environ.get("OPENJARVIS_PIPER_EN", "kokoro:bm_george"),
        }

    # -- helpers ---------------------------------------------------------
    def _load(self, name: str) -> Any:
        with self._lock:
            voice = self._voices.get(name)
            if voice is None:
                try:
                    from piper_tts import PiperVoice
                except ImportError:  # older package layout
                    from piper import PiperVoice
                model = self._dir / f"{name}.onnx"
                if not model.exists():
                    raise RuntimeError(f"Piper voice not found: {model}")
                voice = PiperVoice.load(model)
                self._voices[name] = voice
            return voice

    def _kokoro_backend(self) -> Any:
        if self._kokoro is None:
            from openjarvis.speech.kokoro_tts import KokoroTTSBackend

            self._kokoro = KokoroTTSBackend()
        return self._kokoro

    def _piper_wav(self, name: str, text: str, speed: float) -> TTSResult:
        try:
            from piper_tts import SynthesisConfig
        except ImportError:
            from piper import SynthesisConfig
        voice = self._load(name)
        cfg = SynthesisConfig(length_scale=1.0 / max(speed, 0.1))
        buf = io.BytesIO()
        with self._lock, wave.open(buf, "wb") as wav:
            voice.synthesize_wav(text, wav, syn_config=cfg)
        audio = buf.getvalue()
        rate = voice.config.sample_rate
        frames = max(len(audio) - 44, 0) // 2
        return TTSResult(
            audio=audio,
            format="wav",
            voice_id=name,
            sample_rate=rate,
            duration_seconds=frames / rate if rate else 0.0,
            metadata={"backend": "piper"},
        )

    # -- TTSBackend API --------------------------------------------------
    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = "auto",
        speed: float = 1.0,
        output_format: str = "wav",
    ) -> TTSResult:
        name = voice_id or "auto"
        if name == "auto":
            name = self._auto[detect_language(text)]
        if name.startswith("kokoro:"):
            return self._kokoro_backend().synthesize(
                text, voice_id=name.split(":", 1)[1], speed=speed, output_format="wav"
            )
        return self._piper_wav(name, text, speed)

    def available_voices(self) -> List[str]:
        if not self._dir.is_dir():
            return ["auto"]
        return ["auto"] + sorted(p.stem for p in self._dir.glob("*.onnx"))

    def health(self) -> bool:
        try:
            try:
                import piper_tts  # noqa: F401
            except ImportError:
                import piper  # noqa: F401
        except ImportError:
            return False
        return any(self._dir.glob("*.onnx")) if self._dir.is_dir() else False


__all__ = ["PiperTTSBackend", "detect_language"]
