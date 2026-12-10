"""
ASR Adapter protocol and implementations for clipper.
"""

import gc
import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path

from ..models import Word

logger = logging.getLogger(__name__)


class ASRAdapter(ABC):
    """Abstract base class for ASR adapters."""

    @abstractmethod
    def transcribe(
        self,
        wav_path: Path,
        *,
        beam_size: int | None = None,
        vad_filter: bool | None = None,
    ) -> list[Word]:
        """Transcribe audio file to words.

        M3d (2026-12-07, docs/spec/m3.md): the optional per-call kwargs
        override the adapter's config values for THIS call (the transcribe
        stage passes the job-scoped `asr_override.json` values through).
        `None` = use the adapter's configured value. Fixture adapters
        accept and ignore them.
        """
        pass

    @abstractmethod
    def close(self) -> None:
        """Close any resources used by the adapter."""
        pass


class FixtureASR(ASRAdapter):
    """Fixture ASR that loads from JSON for testing."""

    def __init__(self, fixture_path: Path = None):
        """
        Initialize the fixture ASR.

        Args:
            fixture_path: Path to JSON fixture file containing words data
        """
        self.fixture_path = fixture_path or Path("tests/fixtures/words.json")
        self._loaded_words = None
        self.last_call_kwargs: dict | None = None  # M3d: test observability

    def transcribe(
        self,
        wav_path: Path,
        *,
        beam_size: int | None = None,
        vad_filter: bool | None = None,
    ) -> list[Word]:
        """Load words from fixture file (M3d kwargs accepted, recorded for
        tests, and otherwise ignored — a fixture has no decode parameters)."""
        self.last_call_kwargs = {"beam_size": beam_size, "vad_filter": vad_filter}
        import json

        with open(self.fixture_path) as f:
            data = json.load(f)

        # Handle both list format and dict format
        if isinstance(data, list):
            words_data = data
        elif isinstance(data, dict) and "words" in data:
            words_data = data["words"]
        else:
            raise ValueError(
                "Fixture must contain either a list of words or a dict with 'words' key"
            )

        # Validate and create Word objects (skip empty text words)
        words = []
        for word_data in words_data:
            text = (word_data or {}).get("text", "")
            if not text.strip():
                continue
            word = Word(**word_data)
            words.append(word)

        self._loaded_words = words
        return words

    def close(self) -> None:
        """No-op close method."""
        pass


class FasterWhisperASR(ASRAdapter):
    """Faster whisper ASR adapter that loads model lazily on first use.

    Device policy (2026-12-07): `cfg.asr.device` is `"auto"` (default),
    `"cpu"`, or `"cuda[:N]` (explicit pin). `auto` tries GPU0 first
    (float16 → int8) and only falls back to CPU when the GPU attempts
    fail — the load diagnostic lists every attempt so a CPU fallback is
    visible, never silent. GPU0 (2080 Super) only — never the P100s.
    """

    def __init__(self, cfg):
        """
        Initialize the faster-whisper ASR adapter.

        Args:
            cfg: Configuration object containing device and model settings
        """
        self.cfg = cfg
        self._model = None
        self._model_device = None
        # P4 (2026-12-10): set when `auto` fell off the GPU path onto CPU.
        # The fallback was loud in the LOG but invisible on the dashboard —
        # a VRAM-full box silently ran int8 on CPU (4-7x slower than fp16
        # on GPU; measured 2026-12-10). The transcribe stage mirrors this
        # into the job head as a visible warn line.
        self.last_load_note: str | None = None
        self._model_compute = None

    def _device_attempts(self) -> list[tuple[str, str, int]]:
        """Ordered `(ct2 device, compute_type, device_index)` attempts.

        `auto` (default): GPU0 float16 → GPU0 int8 → CPU int8.
        Explicit `cpu` / `cuda[:N]`: exactly one attempt, no fallback.
        Configured `compute_type` wins for CPU and explicit-cuda plans;
        `auto` pins float16 for its primary GPU attempt (best quality on
        the 2080 Super; int8 kept as a VRAM-degrade step).
        """
        asr_cfg = self.cfg.asr
        device = (getattr(asr_cfg, "device", "auto") or "auto").strip().lower()
        compute = (getattr(asr_cfg, "compute_type", None) or "").strip() or None
        if device == "auto":
            return [("cuda", "float16", 0), ("cuda", "int8", 0), ("cpu", "int8", 0)]
        if device == "cpu":
            return [("cpu", compute or "int8", 0)]
        # `cuda` / `cuda:N` — explicit pin, never fall back.
        index = 0
        if ":" in device:
            try:
                index = int(device.split(":", 1)[1])
            except ValueError:
                index = 0
        return [("cuda", compute or "float16", index)]

    def _load_model(self):
        """Load the whisper model lazily (first transcription)."""
        if self._model is not None:
            return  # Already loaded

        # Lazy import: faster_whisper stays optional for CPU-only tests
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError(
                "faster_whisper not installed: `pip install faster-whisper`"
            ) from e

        attempts = self._device_attempts()
        errors: list[str] = []
        for device, compute_type, device_index in attempts:
            try:
                self._model = WhisperModel(
                    model_size_or_path=self.cfg.asr.model or "large-v3-turbo",
                    device=device,
                    compute_type=compute_type,
                    device_index=device_index,
                    # ctranslate2 >= 4.9 rejects intra_threads=0
                    # (faster-whisper's default)
                    cpu_threads=os.cpu_count() or 1 if device == "cpu" else 0,
                )
            except Exception as e:  # noqa: BLE001 — record and try the next attempt
                errors.append(f"{device}/{compute_type} (index {device_index}): {e}")
                continue
            self._model_device = device
            self._model_compute = compute_type
            if device == "cpu" and any(a[0] == "cuda" for a in attempts):
                # Loud — silent CPU fallback was exactly the 2026-12-07
                # complaint ("not utilising the GPU"). Common cause on this
                # host: Ollama/llama-server holding GPU0 VRAM (nvidia-smi).
                self.last_load_note = (
                    "ASR ran on CPU int8 — GPU attempts failed first: "
                    + " | ".join(errors)[:300]
                )
                logger.warning(
                    "ASR falling back to CPU int8 — GPU attempts failed: %s. "
                    "Check `nvidia-smi` for VRAM held by other processes "
                    "(e.g. ollama); GPU0 float16/int8 is tried first "
                    "automatically.",
                    " | ".join(errors),
                )
            logger.info(
                "ASR model %s loaded on %s/%s (index %s)",
                self.cfg.asr.model, device, compute_type, device_index,
            )
            return
        raise RuntimeError(
            "could not load the Whisper model on any device — attempts: "
            + " | ".join(errors)
        )

    def transcribe(
        self,
        wav_path: Path,
        *,
        beam_size: int | None = None,
        vad_filter: bool | None = None,
    ) -> list[Word]:
        """Transcribe audio file using faster-whisper.

        M3d (docs/spec/m3.md): `beam_size` / `vad_filter` resolve as
        per-call value ?? config value (the old hardcoded 5 / True are now
        the config defaults — behavior-preserving).
        """
        if self._model is None:
            self._load_model()

        # Run transcription with specified parameters
        segments, info = self._model.transcribe(
            str(wav_path),
            word_timestamps=True,
            vad_filter=(
                vad_filter if vad_filter is not None
                else self.cfg.asr.vad_filter
            ),
            condition_on_previous_text=False,
            beam_size=(
                beam_size if beam_size is not None
                else self.cfg.asr.beam_size
            ),
        )

        # Convert to Word objects (as per task requirements)
        words = []
        for segment in segments:
            for word in segment.words:
                # Skip empty text words
                if not word.word.strip():
                    continue

                word_obj = Word(
                    start=float(word.start),
                    end=float(word.end),
                    text=word.word.strip(),
                    prob=float(word.probability)
                )
                words.append(word_obj)

        return words

    def close(self) -> None:
        """Close the model and free resources."""
        if self._model is not None:
            # Clear the model reference
            self._model = None
            # Force garbage collection to release memory
            gc.collect()


def get_adapter(cfg):
    """
    Factory function to get appropriate ASR adapter.

    Args:
        cfg: Configuration object

    Returns:
        ASRAdapter instance
    """
    return FasterWhisperASR(cfg)
