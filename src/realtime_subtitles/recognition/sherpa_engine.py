"""A sherpa-onnx streaming transducer behind the engine interface (RE1, RE2)."""

from pathlib import Path

import numpy as np
import sherpa_onnx

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.recognition.engine import RecognitionEvent, SentenceTracker
from realtime_subtitles.recognition.models import ModelSpec

# Silence fed after the last chunk so the model decodes the stream's tail:
# one 480 ms chunk plus the encoder's look-ahead, with room to spare.
TAIL_SILENCE_SECONDS = 1.0
# Threads per recognizer; the PC test sets it per PC (RE4, RE7).
DEFAULT_THREADS = 2


class SherpaTransducerEngine:
    """One stream's recognizer. Endpoints use sherpa-onnx's default rules."""

    def __init__(self, spec: ModelSpec, folder: Path, source: str, num_threads: int = DEFAULT_THREADS):
        if spec.kind != "transducer":
            raise ValueError(f"{spec.key} is a {spec.kind} model, not a transducer")
        self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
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
        )
        self._stream = self._recognizer.create_stream()
        self._tracker = SentenceTracker(source, spec.language_guess)

    def accept(self, samples: np.ndarray) -> list[RecognitionEvent]:
        self._stream.accept_waveform(RECOGNIZER_RATE, samples)
        return self._decode()

    def finish(self) -> list[RecognitionEvent]:
        self._stream.accept_waveform(RECOGNIZER_RATE, np.zeros(int(TAIL_SILENCE_SECONDS * RECOGNIZER_RATE), np.float32))
        self._stream.input_finished()
        return self._decode() + self._tracker.close()

    def _decode(self) -> list[RecognitionEvent]:
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
        result = self._recognizer.get_result_all(self._stream)
        # start_time is the sentence's start in the stream; token times are
        # relative to it, and run a little late (a token is timed when the
        # model emits it).
        times = result.timestamps or [0.0]
        at_endpoint = self._recognizer.is_endpoint(self._stream)
        events = self._tracker.update(
            result.text.strip(), result.start_time + times[0], result.start_time + times[-1], at_endpoint
        )
        if at_endpoint:
            self._recognizer.reset(self._stream)
        return events
