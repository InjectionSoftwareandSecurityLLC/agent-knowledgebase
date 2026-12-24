"""On-device speech for the LiveKit worker: no cloud speech service needed.

WhisperSTT turns the caller's speech into text with faster-whisper running on
this machine's CPU. It is not a streaming service; the AgentSession puts voice
activity detection in front of it and hands it one finished utterance at a time.

SayTTS speaks the reply with the macOS `say` voice, reusing the harness's own
synthesize() so the voice and cleaning match the rest of the app. The worker can
change voice and rate per call with update_options().

Transcript text is never logged.
"""
from __future__ import annotations

import asyncio
import functools
import io
import re
import threading
import wave

import numpy as np
from livekit import rtc
from livekit.agents import stt, tokenize, tts, utils
from livekit.agents.tokenize import _basic_sent, token_stream
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN, APIConnectOptions, NotGivenOr

from .. import voice as harness_voice

_DOT_PLACEHOLDER = "\uE000"
# Protect dots immediately followed by a word char (filenames like README.md, zlive.json,
# dotfiles like .venv, dotted identifiers like os.path) so SentenceTokenizer never splits them.
_INNER_DOT_RE = re.compile(r"\.(?=[A-Za-z0-9_])")
_CLAUSE_BOUNDARY_RE = re.compile(r"[,;:](?=\s)")


def _code_safe_split_sentences(
    text: str,
    min_sentence_len: int = 20,
    retain_format: bool = False,
) -> list[tuple[str, int, int]]:
    protected = _INNER_DOT_RE.sub(_DOT_PLACEHOLDER, text)
    parts = _basic_sent.split_sentences(
        protected, min_sentence_len=min_sentence_len, retain_format=retain_format
    )
    return [(s.replace(_DOT_PLACEHOLDER, "."), start, end) for s, start, end in parts]


def _leading_clause_tokens(
    text: str, min_sentence_len: int
) -> list[tuple[str, int, int]] | None:
    if len(text) <= min_sentence_len:
        return None
    for m in _CLAUSE_BOUNDARY_RE.finditer(text):
        cut = m.end()
        if cut < min_sentence_len:
            continue
        tail = text[cut:].strip()
        if not tail:
            continue
        head = text[:cut].strip()
        if not head:
            continue
        tail_start = text.find(tail, cut)
        return [(head, 0, cut), (tail, tail_start, len(text))]
    return None


class CodeSafeSentenceTokenizer(tokenize.SentenceTokenizer):
    """Drop-in replacement for LiveKit's basic.SentenceTokenizer that never splits
    filenames (README.md, zlive.json), dotfiles (.venv), or dotted identifiers on `.`."""

    def __init__(
        self,
        *,
        min_sentence_len: int = 20,
        stream_context_len: int = 10,
        retain_format: bool = False,
        first_clause: bool = False,
    ) -> None:
        self._min_sentence_len = min_sentence_len
        self._stream_context_len = stream_context_len
        self._retain_format = retain_format
        self._first_clause = first_clause

    def tokenize(self, text: str, *, language: str | None = None) -> list[str]:
        return [
            tok[0]
            for tok in _code_safe_split_sentences(
                text,
                min_sentence_len=self._min_sentence_len,
                retain_format=self._retain_format,
            )
        ]

    def stream(self, *, language: str | None = None) -> tokenize.SentenceStream:
        first_pending = [self._first_clause]
        min_len = self._min_sentence_len
        retain = self._retain_format

        def _tokenizer(text: str) -> list[tuple[str, int, int]]:
            if first_pending[0]:
                leading = _leading_clause_tokens(text, min_len)
                if leading is not None:
                    first_pending[0] = False
                    return leading
            parts = _code_safe_split_sentences(
                text, min_sentence_len=min_len, retain_format=retain
            )
            if first_pending[0] and len(parts) > 1:
                first_pending[0] = False
            return parts

        return token_stream.BufferedSentenceStream(
            tokenizer=_tokenizer,
            min_token_len=min_len,
            min_ctx_len=self._stream_context_len,
        )

WHISPER_RATE = 16000
SILENCE_RMS = 0.001
_MODELS: dict[tuple[str, str], object] = {}
_MODELS_LOCK = threading.Lock()


def _load_model(model: str, compute_type: str):
    key = (model, compute_type)
    with _MODELS_LOCK:
        if key not in _MODELS:
            from faster_whisper import WhisperModel

            _MODELS[key] = WhisperModel(model, device="cpu", compute_type=compute_type)
        return _MODELS[key]


def _to_mono_float(frames) -> np.ndarray:
    """Merge frames into mono float32 in [-1, 1] at 16 kHz."""
    items = [frames] if isinstance(frames, rtc.AudioFrame) else list(frames)
    if not items:
        return np.zeros(0, dtype=np.float32)
    frame = rtc.combine_audio_frames(items) if len(items) > 1 else items[0]
    data = np.frombuffer(bytes(frame.data), dtype=np.int16).astype(np.float32) / 32768.0
    channels = max(1, frame.num_channels)
    if channels > 1:
        data = data[: len(data) // channels * channels].reshape(-1, channels).mean(axis=1)
    rate = frame.sample_rate
    if rate != WHISPER_RATE and len(data):
        n_out = max(1, int(round(len(data) * WHISPER_RATE / rate)))
        data = np.interp(
            np.linspace(0, len(data) - 1, n_out), np.arange(len(data)), data
        ).astype(np.float32)
    return data.astype(np.float32, copy=False)


class WhisperSTT(stt.STT):
    def __init__(self, *, model: str = "base.en", compute_type: str = "int8") -> None:
        super().__init__(
            capabilities=stt.STTCapabilities(streaming=False, interim_results=False)
        )
        self._model_name = model
        self._compute_type = compute_type

    @property
    def model(self) -> str:
        return self._model_name

    @property
    def provider(self) -> str:
        return "faster-whisper"

    def preload(self) -> None:
        """Load the model now (call at worker prewarm); later calls reuse it."""
        _load_model(self._model_name, self._compute_type)

    def _transcribe(self, audio: np.ndarray, language: str | None) -> str:
        whisper = _load_model(self._model_name, self._compute_type)
        segments, _info = whisper.transcribe(
            audio,
            beam_size=1,
            vad_filter=False,
            language="en" if self._model_name.endswith(".en") else (language or None),
            condition_on_previous_text=False,
        )
        return " ".join(s.text.strip() for s in segments).strip()

    async def _recognize_impl(
        self,
        buffer: utils.AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        lang = language if isinstance(language, str) else None
        audio = _to_mono_float(buffer)
        text = ""
        # Whisper invents words ("You") on silence, so skip near-silent audio.
        if audio.size and float(np.sqrt(np.mean(audio**2))) > SILENCE_RMS:
            text = await asyncio.to_thread(self._transcribe, audio, lang)
        out_lang = "en" if self._model_name.endswith(".en") else (lang or "")
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(language=out_lang, text=text)],
        )


class SayTTS(tts.TTS):
    def __init__(self, *, voice: str | None = None, rate: int | None = None) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=22050,
            num_channels=1,
        )
        self._voice = voice
        self._rate = rate

    @property
    def model(self) -> str:
        return "macos-say"

    @property
    def provider(self) -> str:
        return "apple"

    def update_options(self, *, voice: str | None = None, rate: int | None = None) -> None:
        self._voice = voice
        self._rate = rate

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return _SayStream(tts=self, input_text=text, conn_options=conn_options)


class _SayStream(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        owner: SayTTS = self._tts  # type: ignore[assignment]
        try:
            wav_bytes = await asyncio.to_thread(
                harness_voice.synthesize, self._input_text, owner._voice, owner._rate
            )
        except ValueError:
            # Nothing speakable after cleaning. The 1.9.5 base class raises
            # APIError if non-blank text produces no audio, so emit 20 ms of
            # silence (inaudible) instead of failing the turn.
            output_emitter.initialize(
                request_id=utils.shortuuid(),
                sample_rate=owner.sample_rate,
                num_channels=1,
                mime_type="audio/pcm",
            )
            output_emitter.push(bytes(owner.sample_rate // 50 * 2))
            output_emitter.flush()
            return
        with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
            rate = wav.getframerate()
            frames = wav.readframes(wav.getnframes())
        output_emitter.initialize(
            request_id=utils.shortuuid(),
            sample_rate=rate,
            num_channels=1,
            mime_type="audio/pcm",
        )
        output_emitter.push(frames)
        output_emitter.flush()


class ClonedTTS(tts.TTS):
    """Local zero-shot cloned voice (Apple Silicon MLX or cross-platform PyTorch via custom_voice.py)."""

    def __init__(self, *, steps: int | None = None) -> None:
        from . import custom_voice

        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=custom_voice.SAMPLE_RATE,
            num_channels=1,
        )
        self._steps = steps if steps is not None else custom_voice.DEFAULT_STEPS

    @property
    def model(self) -> str:
        from . import custom_voice
        return custom_voice.active_engine()

    @property
    def provider(self) -> str:
        return "local-clone"

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return _ClonedStream(tts=self, input_text=text, conn_options=conn_options)


class _ClonedStream(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        from . import custom_voice

        owner: ClonedTTS = self._tts  # type: ignore[assignment]
        clean = harness_voice.pronounce_for_tts(self._input_text)
        if not clean:
            output_emitter.initialize(
                request_id=utils.shortuuid(),
                sample_rate=owner.sample_rate,
                num_channels=1,
                mime_type="audio/pcm",
            )
            output_emitter.push(bytes(owner.sample_rate // 50 * 2))
            output_emitter.flush()
            return
        inited = False
        async for pcm, rate in custom_voice.async_stream_pcm(clean, steps=owner._steps):
            if not inited:
                output_emitter.initialize(
                    request_id=utils.shortuuid(),
                    sample_rate=rate,
                    num_channels=1,
                    mime_type="audio/pcm",
                )
                inited = True
            output_emitter.push(pcm)
        if not inited:
            output_emitter.initialize(
                request_id=utils.shortuuid(),
                sample_rate=owner.sample_rate,
                num_channels=1,
                mime_type="audio/pcm",
            )
            output_emitter.push(bytes(owner.sample_rate // 50 * 2))
        output_emitter.flush()


class SwitchableTTS(tts.TTS):
    """Delegates synthesis/streaming to whichever named TTS backend is currently selected.

    Allows real-time voice switching mid-call via `set_mode()` when `kb.tts_mode` changes.
    """

    def __init__(self, backends: dict[str, tts.TTS], initial: str) -> None:
        self._backends = dict(backends)
        self._mode = initial if initial in self._backends else next(iter(self._backends))
        cur = self._backends[self._mode]
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=True),
            sample_rate=cur.sample_rate,
            num_channels=cur.num_channels,
        )

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def active_tts(self) -> tts.TTS:
        return self._backends[self._mode]

    @property
    def model(self) -> str:
        return self.active_tts.model

    @property
    def provider(self) -> str:
        return self.active_tts.provider

    def set_mode(self, mode: str) -> str:
        m = (mode or "").strip().lower()
        if m in self._backends:
            self._mode = m
        return self._mode

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return self.active_tts.synthesize(text, conn_options=conn_options)

    def stream(
        self, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.SynthesizeStream:
        return self.active_tts.stream(conn_options=conn_options)

    async def aclose(self) -> None:
        for b in self._backends.values():
            try:
                await b.aclose()
            except Exception:
                pass
