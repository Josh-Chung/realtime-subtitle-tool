"""sherpa-onnx recognizers behind the engine interface (RE1, RE2, RE3).

A streaming transducer (X-ASR, the bilingual Zipformer) gives partials and
finals; SenseVoice reads one phrase at a time, cut by Silero VAD, and gives
finals only. create_engine builds whichever the model list names.
"""

import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import sherpa_onnx

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.recognition.engine import FINAL, Engine, RecognitionEvent, SentenceTracker
from realtime_subtitles.recognition.models import ModelSpec, load_model_spec, model_dir

# Silence fed after the last chunk so the model decodes the stream's tail:
# one 480 ms chunk plus the encoder's look-ahead, with room to spare.
TAIL_SILENCE_SECONDS = 1.0
# Threads per recognizer; the PC test sets it per PC (RE4, RE7).
DEFAULT_THREADS = 2
# How much speech the voice activity detector may hold; above its own
# 20 s phrase limit.
VAD_BUFFER_SECONDS = 30
LANGUAGE_TAG = re.compile(r"<\|(zh|en)\|>")


def load_transducer(spec: ModelSpec, folder: Path, num_threads: int = DEFAULT_THREADS,
                    line_closing_silence: float | None = None):
    """Load a streaming transducer model; endpoints use sherpa-onnx's default rules.

    line_closing_silence, if given, replaces the silence after speech that
    closes a line (sherpa-onnx's rule 2, 1.2 s by default); the app gives the
    Settings Contract's (row 19), and the pipeline timing tool can give
    another to measure it.
    """
    if spec.kind != "transducer":
        raise ValueError(f"{spec.key} is a {spec.kind} model, not a transducer")
    rules = {} if line_closing_silence is None else {"rule2_min_trailing_silence": line_closing_silence}
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(spec.path_of(folder, "tokens")),
        encoder=str(spec.path_of(folder, "encoder")),
        decoder=str(spec.path_of(folder, "decoder")),
        joiner=str(spec.path_of(folder, "joiner")),
        num_threads=num_threads,
        sample_rate=RECOGNIZER_RATE,
        feature_dim=spec.feature_dim,
        decoding_method="greedy_search",
        model_type=spec.model_type,
        enable_endpoint_detection=True,
        **rules,
    )


class SherpaTransducerEngine:
    """One stream's recognition: its own decoding state over a loaded model.

    The model is loaded here, or passed in to share one loaded model between
    streams; the decoding state (sherpa-onnx's stream) is always this
    engine's own, and only this engine's thread may use it.

    An endpoint that heard nothing starts a fresh decoding state rather than
    resetting the old one: after half a minute or more of silence (music
    paused), a reset state lost the first 2-3 s of speech that followed
    (measured 2026-12-12). The fresh state is given the latest chunk again,
    where speech may begin unheard; it was silence to the old state, so no
    word repeats. Times stay on the stream's own clock.
    """

    def __init__(self, spec: ModelSpec, folder: Path, source: str, num_threads: int = DEFAULT_THREADS, recognizer=None):
        self.recognizer = recognizer or load_transducer(spec, folder, num_threads)
        self._stream = self.recognizer.create_stream()
        self._tracker = SentenceTracker(source, spec.language_guess)
        self._fed = 0  # samples accepted before the latest chunk
        self._clock = 0.0  # where the current decoding state's time 0 falls on the stream's clock, in seconds

    def accept(self, samples: np.ndarray) -> list[RecognitionEvent]:
        self._stream.accept_waveform(RECOGNIZER_RATE, samples)
        events = self._decode(samples)
        self._fed += samples.size
        return events

    def finish(self) -> list[RecognitionEvent]:
        self._stream.accept_waveform(RECOGNIZER_RATE, np.zeros(int(TAIL_SILENCE_SECONDS * RECOGNIZER_RATE), np.float32))
        self._stream.input_finished()
        return self._decode(None) + self._tracker.close()

    def _decode(self, latest: np.ndarray | None) -> list[RecognitionEvent]:
        while self.recognizer.is_ready(self._stream):
            self.recognizer.decode_stream(self._stream)
        result = self.recognizer.get_result_all(self._stream)
        # start_time is the sentence's start in the stream; token times are
        # relative to it, and run a little late (a token is timed when the
        # model emits it).
        times = result.timestamps or [0.0]
        start = self._clock + result.start_time
        at_endpoint = self.recognizer.is_endpoint(self._stream)
        text = result.text.strip()
        events = self._tracker.update(text, start + times[0], start + times[-1], at_endpoint)
        if at_endpoint and not text and latest is not None:
            self._stream = self.recognizer.create_stream()  # nothing heard: start afresh (see the class note)
            self._stream.accept_waveform(RECOGNIZER_RATE, latest)
            self._clock = self._fed / RECOGNIZER_RATE
        elif at_endpoint:
            self.recognizer.reset(self._stream)
        return events


def language_of(tag: str) -> str:
    """SenseVoice's "<|zh|>" or "<|en|>" as "zh" or "en"; anything else is ""."""
    match = LANGUAGE_TAG.fullmatch(tag.strip())
    return match.group(1) if match else ""


class SherpaSenseVoiceEngine:
    """Phrase by phrase: Silero VAD cuts the speech, SenseVoice reads each phrase.

    VAD uses sherpa-onnx's default rules (a phrase ends after 0.5 s of
    silence, and is at most 20 s long). Each phrase becomes one final with
    the model's language guess; there are no partials.
    """

    def __init__(self, spec: ModelSpec, folder: Path, vad: ModelSpec, vad_folder: Path, source: str, num_threads: int = DEFAULT_THREADS):
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(spec.path_of(folder, "model")),
            tokens=str(spec.path_of(folder, "tokens")),
            num_threads=num_threads,
            sample_rate=RECOGNIZER_RATE,
            use_itn=True,  # punctuation, as the subtitles would show it
        )
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(vad.path_of(vad_folder, "model"))
        config.sample_rate = RECOGNIZER_RATE
        self._vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=VAD_BUFFER_SECONDS)
        self._window = config.silero_vad.window_size
        self._pending = np.zeros(0, dtype=np.float32)
        self._source = source

    def accept(self, samples: np.ndarray) -> list[RecognitionEvent]:
        self._pending = np.concatenate([self._pending, samples])
        whole = len(self._pending) // self._window * self._window
        for offset in range(0, whole, self._window):
            self._vad.accept_waveform(self._pending[offset : offset + self._window])
        self._pending = self._pending[whole:]
        return self._read_phrases()

    def finish(self) -> list[RecognitionEvent]:
        if self._pending.size:
            self._vad.accept_waveform(np.pad(self._pending, (0, self._window - self._pending.size)))
            self._pending = np.zeros(0, dtype=np.float32)
        self._vad.flush()
        return self._read_phrases()

    def _read_phrases(self) -> list[RecognitionEvent]:
        events = []
        while not self._vad.empty():
            phrase = self._vad.front
            stream = self._recognizer.create_stream()
            stream.accept_waveform(RECOGNIZER_RATE, phrase.samples)
            self._recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            start = phrase.start / RECOGNIZER_RATE
            if text:
                end = start + len(phrase.samples) / RECOGNIZER_RATE
                events.append(RecognitionEvent(FINAL, text, self._source, start, end, language_of(stream.result.lang)))
            self._vad.pop()
        return events


def load_punctuation(spec: ModelSpec, folder: Path):
    model = sherpa_onnx.OfflinePunctuationModelConfig(ct_transformer=str(spec.path_of(folder, "model")), num_threads=1)
    return sherpa_onnx.OfflinePunctuation(sherpa_onnx.OfflinePunctuationConfig(model=model))


class PunctuatedEngine:
    """Adds punctuation to another engine's finals, for a model without its own."""

    def __init__(self, inner: Engine, spec: ModelSpec, folder: Path, punctuation=None):
        """punctuation: a model already loaded, for one thread at a time; loaded here if None."""
        self.punctuation = punctuation or load_punctuation(spec, folder)
        self._inner = inner

    def accept(self, samples: np.ndarray) -> list[RecognitionEvent]:
        return self._punctuate(self._inner.accept(samples))

    def finish(self) -> list[RecognitionEvent]:
        return self._punctuate(self._inner.finish())

    def _punctuate(self, events: list[RecognitionEvent]) -> list[RecognitionEvent]:
        return [replace(e, text=self.punctuation.add_punctuation(e.text)) if e.kind == FINAL else e for e in events]


def create_engines(key: str, sources: list[str], num_threads: int = DEFAULT_THREADS, shared: bool = False) -> dict[str, Engine]:
    """One engine per source for the model the list names, with its helper models.

    shared=True loads a streaming transducer once for all the sources, each
    keeping its own decoding state (a deviation from CA1's "its own
    recognizer", measured by the PC test and decided by Josh).
    """
    spec = load_model_spec(key)
    if spec.kind == "transducer":
        recognizer = load_transducer(spec, model_dir(spec), num_threads) if shared else None
        engines: dict[str, Engine] = {}
        for source in sources:
            engine: Engine = SherpaTransducerEngine(spec, model_dir(spec), source, num_threads, recognizer)
            if spec.punctuation:
                punctuation = load_model_spec(spec.punctuation)
                engine = PunctuatedEngine(engine, punctuation, model_dir(punctuation))
            engines[source] = engine
        return engines
    if shared:
        raise ValueError(f"sharing one model is built for streaming transducers only, not {spec.kind}")
    if spec.kind == "sense_voice":
        vad = load_model_spec(spec.vad)
        return {source: SherpaSenseVoiceEngine(spec, model_dir(spec), vad, model_dir(vad), source, num_threads) for source in sources}
    raise ValueError(f"{key} is a {spec.kind} model, not a recognizer")


def create_engine(key: str, source: str, num_threads: int = DEFAULT_THREADS) -> Engine:
    """One source's engine for the model the list names."""
    return create_engines(key, [source], num_threads)[source]


class EngineMaker:
    """The app's engines: the model loaded once, a fresh decoder for every stream started.

    A sherpa-onnx stream that has finished takes no more audio, so each
    session, and each source switched on mid-session, needs a new one --
    while loading the model again would take seconds. The recognizer is
    shared by both sources, each with its own decoding state (the PC test's
    measured deviation from CA1); a punctuation model, for a recognizer that
    needs one, is kept per source, since one source's streams never overlap
    while the two sources' threads run at once.
    """

    def __init__(self, key: str, num_threads: int = DEFAULT_THREADS, line_closing_silence: float | None = None):
        """line_closing_silence: as load_transducer's; None keeps sherpa-onnx's default. The app always
        gives the Settings Contract's (row 19), so a library update cannot change it."""
        self._spec = load_model_spec(key)
        if self._spec.kind != "transducer":
            raise ValueError(f"sharing one model is built for streaming transducers only, not {self._spec.kind}")
        self._folder, self._num_threads = model_dir(self._spec), num_threads
        self.recognizer = load_transducer(self._spec, self._folder, num_threads, line_closing_silence)
        self._punctuation: dict[str, object] = {}

    def __call__(self, source: str) -> Engine:
        engine: Engine = SherpaTransducerEngine(self._spec, self._folder, source, self._num_threads, self.recognizer)
        if not self._spec.punctuation:
            return engine
        spec = load_model_spec(self._spec.punctuation)
        if source not in self._punctuation:
            self._punctuation[source] = load_punctuation(spec, model_dir(spec))
        return PunctuatedEngine(engine, spec, model_dir(spec), self._punctuation[source])
