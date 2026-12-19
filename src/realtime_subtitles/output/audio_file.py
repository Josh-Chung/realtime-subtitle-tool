"""The session's audio file: one mixed MP3 in the save folder (AF1-AF5, SF1, SF3).

Both sources reach it from their capture threads as the 16 kHz mono copies
the recognizers hear, each stamped with its place on the session's clock
(pipeline/stream_worker.py). Its own thread mixes them every half second,
one second behind the clock, so audio that arrives a little late still lands
in its place; a stretch no source delivered is silence, so the file keeps the
session's time and every SRT cue lines up with it (AF3). Each source keeps
its own level, sample for sample; only a peak the sum would carry past
CEILING is caught, by a limiter that turns the level down smoothly just
before it and back up slowly after, never bending the waveform (AF2). Each
half second's MP3 frames
are written and flushed at once, so a crash loses at most the last 2 seconds
(AF4). Handing audio over never waits on the disk: the capture threads share
only the mixer, never the file, so a save folder on a disk that is waking
up cannot overflow a device's buffer (MEMORY.md Error Memory, --record).

The encoder is lameenc (LAME, LGPL; docs/third-party-licenses.md): 32 kbps
CBR, mono, 16 kHz. It writes no LAME header, so players do not skip the
coder's start delay; each file leaves out its first START_DELAY_SAMPLES
instead, so a sound at session time t plays at t.

Below 1 GB of free disk, audio saving stops with a notice (AF5). A missing
save folder sends the file to the default folder; a folder lost mid-session
moves saving there, into a new file named by the time of the move whose time
counts from the move; when no folder can be written, audio saving stops with
a notice (SF3). Subtitles and the transcript go on in every case.
"""

import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import lameenc
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED, SavingNotice, session_name

AUDIO = "audio"  # the saving switch's name, in notices and logs
RATE = RECOGNIZER_RATE
BIT_RATE_KBPS = 32  # AF2: speech quality, about 15 MB an hour
ENCODER_QUALITY = 2  # LAME's best: 16 kHz mono costs little CPU at any setting
# LAME's 576-sample encoder delay plus the standard 529-sample decoder delay,
# measured 2026-12-11 with ffmpeg 8.0.1: a 1 kHz tone fed at 1.000 s decoded
# at 1.069 s, at qualities 2, 5 and 7 alike. The M5 tone check guards it.
START_DELAY_SAMPLES = 1105
WRITE_SECONDS = 0.5  # AF4: written and flushed at least once a second
LAG_SECONDS = 1.0  # how late a source's audio may arrive and still be mixed in
MIN_FREE_BYTES = 1024 ** 3  # AF5: 1 GB
CEILING = 0.9  # about -0.9 dBFS: the mix never passes it, leaving MP3's own overshoot its room
LOOKAHEAD = round(0.005 * RATE)  # the limiter sees a peak 5 ms ahead, and ramps down over that time
RELEASE_SECONDS = 0.1  # after a peak, the level comes back over about this long
UNITY = 1.0 - 1e-6  # a gain this close to 1 is 1: 16-bit samples cannot show the difference
FULL_SCALE = 32767


def _low_disk() -> str:
    return t("Audio saving stopped: less than 1 GB is free on the disk. Subtitles continue.")


def _no_folder() -> str:
    return t("The audio can't be saved: no save folder can be written. Subtitles continue.")


class Limiter:
    """Catches only a peak that would pass CEILING; everything else keeps its own level, sample for sample.

    It looks LOOKAHEAD samples ahead, so the level is already down when a peak
    arrives, ramping there over those samples instead of jumping (a jump is a
    click); after the peak it comes back over about RELEASE_SECONDS. The
    waveform keeps its shape: bending it, as a clipper does, adds harsh
    harmonics. The output runs LOOKAHEAD samples behind the input; the file
    leaves those out at its start, so its time still matches the session's.
    """

    def __init__(self):
        self._ahead = np.zeros(LOOKAHEAD, dtype=np.float32)  # input seen, not yet given out
        self._lows = np.ones(LOOKAHEAD, dtype=np.float32)  # the last LOOKAHEAD look-ahead lows, for the ramp
        self._gain = 1.0
        self._recovery = 1.0 - float(np.exp(-1.0 / (RELEASE_SECONDS * RATE)))  # per sample, of the way back to 1

    def process(self, mixed: np.ndarray) -> np.ndarray:
        """As many samples out as in, LOOKAHEAD behind."""
        if not mixed.size:  # the first second of a session: the mix waits LAG_SECONDS behind the clock
            return mixed.astype(np.float32)
        heard = np.concatenate([self._ahead, mixed.astype(np.float32)])
        allowed = CEILING / np.maximum(np.abs(heard), CEILING)  # the most gain each sample can take: 1 below CEILING
        lows = np.concatenate([self._lows, sliding_window_view(allowed, LOOKAHEAD + 1).min(axis=1)])
        ramp = sliding_window_view(lows, LOOKAHEAD + 1).mean(axis=1)  # never above what any sample allows
        self._ahead, self._lows = heard[mixed.size:], lows[mixed.size:]
        out = heard[:mixed.size]
        if self._gain == 1.0 and ramp.min() == 1.0:
            return out  # nothing loud: the samples pass as they are
        gains = np.empty(mixed.size)
        gain = self._gain
        for index, target in enumerate(ramp):
            recovered = gain + (1.0 - gain) * self._recovery
            gain = min(float(target), 1.0 if recovered > UNITY else recovered)
            gains[index] = gain
        self._gain = gain
        return (out * gains).astype(np.float32)

    def flush(self) -> np.ndarray:
        """The last LOOKAHEAD samples, at the end."""
        return self.process(np.zeros(LOOKAHEAD, dtype=np.float32))


class Mixer:
    """Both sources' audio on the session's clock, handed out in order as one track. Not thread-safe."""

    def __init__(self, position: int = 0):
        self.position = position  # the next sample to hand out
        self.furthest = position  # the end of the latest audio delivered
        self._chunks: list[tuple[int, np.ndarray]] = []

    def add(self, position: int, samples: np.ndarray) -> None:
        if samples.size:
            self._chunks.append((position, samples))
            self.furthest = max(self.furthest, position + samples.size)

    def take(self, until: int) -> np.ndarray:
        """The mix from position to until: silence where no source delivered; what came too late is left out."""
        out = np.zeros(max(0, until - self.position), dtype=np.float32)
        kept = []
        for start, samples in self._chunks:
            end = start + samples.size
            low, high = max(start, self.position), min(end, until)
            if high > low:
                out[low - self.position:high - self.position] += samples[low - start:high - start]
            if end > until:
                kept.append((max(start, until), samples[max(0, until - start):]))
        self._chunks = kept
        self.position = max(self.position, until)
        return out


def _create(path: Path):
    return open(path, "xb")  # only ever created: an existing file is never overwritten (SF3)


def _free_bytes(folder: Path) -> int:
    return shutil.disk_usage(folder).free


def _new_encoder():
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(BIT_RATE_KBPS)
    encoder.set_in_sample_rate(RATE)
    encoder.set_channels(1)
    encoder.set_quality(ENCODER_QUALITY)
    return encoder


class AudioFile:
    """The session's MP3. Capture threads call add(); its own thread writes; close() from any thread, more than once.

    Two locks: the mixer's, held only for moments by add() and by taking a
    mix; and the file's, held by the writing thread and close() while they
    encode and write. add() never takes the file's lock."""

    def __init__(self, chosen: Path, default: Path, wall_start: datetime, notify: Callable = lambda notice: None,
                 now: Callable[[], datetime] = datetime.now, clock: Callable[[], float] = time.monotonic,
                 free_bytes: Callable[[Path], int] = _free_bytes, name: Callable = session_name):
        self._default, self._notify, self._now, self._clock = default, notify, now, clock
        self._free_bytes, self._name = free_bytes, name
        self._mix_lock = threading.Lock()  # the mixer and _taking: capture threads and the writer
        self._file_lock = threading.Lock()  # the encoder and the file: the writer and close()
        self._taking = False  # whether audio from the capture threads is still wanted
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._mixer = Mixer()
        self._limiter = Limiter()  # the writer's own: the file's thread or close()
        self._file = self._encoder = None
        self._skip = 0  # samples still to leave out at the start of the open file
        self._fed = False  # whether the open file's encoder has been given audio
        self.folder: Path | None = None
        self.session_start: float | None = None
        self._taking = self._open([chosen, default], wall_start)  # a move later leaves it as it is
        if self._taking and self.folder != chosen:
            self._tell(SAVING_MOVED, t("The save folder {chosen} is not available. This session's audio is saved in "
                                       "{folder}.", chosen=chosen, folder=self.folder))

    @property
    def written_until(self) -> int:
        """The session sample the mix has been written up to."""
        return self._mixer.position

    def start(self, session_start: float, background: bool = True) -> None:
        """The session's clock starts at session_start, a clock() reading; the writing thread starts with it."""
        self.session_start = session_start
        if background and self._file is not None:
            self._thread = threading.Thread(target=self._run, name="audio-file", daemon=True)
            self._thread.start()

    def add(self, source: str, position: int, samples: np.ndarray) -> None:
        """One source's audio, from its capture thread, at its place on the session's clock (in samples)."""
        with self._mix_lock:
            if self._taking:
                self._mixer.add(position, samples)

    def write(self, line) -> None:
        """The coordinator hands every file its lines: those are the transcript's."""

    def write_ready(self) -> None:
        """Mix, encode, write and flush what is due: everything up to LAG_SECONDS before now."""
        with self._file_lock:
            if self._file is not None and self.session_start is not None:
                self._write(self._elapsed() - round(LAG_SECONDS * RATE))

    def close(self) -> None:
        """Write the rest, up to the session's time now, and close the file; later calls do nothing."""
        self._stopping.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join()
        with self._file_lock:
            with self._mix_lock:
                self._taking = False  # nothing more from the capture threads, so the mixer holds still
            if self._file is not None and self.session_start is not None:
                self._write(max(self._elapsed(), self._mixer.furthest), last=True)
            self._close_file()

    def _run(self) -> None:
        while not self._stopping.wait(WRITE_SECONDS):
            self.write_ready()

    def _elapsed(self) -> int:
        return round((self._clock() - self.session_start) * RATE)

    def _write(self, until: int, last: bool = False) -> None:
        if not self._enough_space(self.folder):
            self._stop(_low_disk())
            return
        with self._mix_lock:
            mixed = self._mixer.take(until)  # moments; the encoding and the disk come after, outside it
        mixed = self._limiter.process(mixed)
        if last:
            mixed = np.concatenate([mixed, self._limiter.flush()])
        try:
            self._encode(mixed, last)
        except OSError as error:
            self._move(error, mixed, last)

    def _encode(self, mixed: np.ndarray, last: bool) -> None:
        skipped = min(self._skip, mixed.size)
        self._skip -= skipped
        pcm = (mixed[skipped:] * FULL_SCALE).astype(np.int16).tobytes()
        data = self._encoder.encode(pcm) if pcm else b""
        self._fed = self._fed or bool(pcm)
        if last:
            data += self._flush()
        if data:
            self._file.write(data)
            self._file.flush()

    def _move(self, error: OSError, mixed: np.ndarray, last: bool) -> None:
        """The folder was lost: go on in the default folder, in a new file whose time starts with this mix."""
        lost = self.folder
        self._close_file()
        log_event("saving_moved", AUDIO, error=type(error).__name__)
        moved_at = self._now()
        if lost == self._default:
            self._stop(_no_folder())
            return
        if not self._open([self._default], moved_at):
            return
        self._tell(SAVING_MOVED, t("The save folder {lost} was lost. The audio goes on in {folder}, in a new file "
                                   "from {moved_at:%H:%M}.", lost=lost, folder=self.folder, moved_at=moved_at))
        try:
            self._encode(mixed, last)
        except OSError:
            self._close_file()
            self._stop(_no_folder())

    def _open(self, folders: list[Path], at: datetime) -> bool:
        for folder in dict.fromkeys(folders):  # each once, in order
            try:
                if folder == self._default:
                    folder.mkdir(parents=True, exist_ok=True)
                if not folder.is_dir():
                    continue
                if not self._enough_space(folder):
                    self._stop(_low_disk())
                    return False
                self._file = _create(folder / f"{self._name(folder, at)}.mp3")
            except OSError:
                continue
            skip = START_DELAY_SAMPLES + LOOKAHEAD  # the encoder's delay and the limiter's
            self.folder, self._encoder, self._skip, self._fed = folder, _new_encoder(), skip, False
            return True
        self._stop(_no_folder())
        return False

    def _enough_space(self, folder: Path) -> bool:
        try:
            return self._free_bytes(folder) >= MIN_FREE_BYTES
        except OSError:  # the folder is gone: writing finds that out and moves
            return True

    def _stop(self, message: str) -> None:
        """Audio saving ends for this session; what was written stays."""
        with self._mix_lock:
            self._taking, self._mixer = False, Mixer(self._mixer.position)  # and what it held is let go
        if self._file is not None:
            try:
                self._file.write(self._flush())
            except OSError:
                pass
        self._close_file()
        self.folder = None
        log_event("saving_stopped", AUDIO)
        self._tell(SAVING_STOPPED, message)

    def _flush(self) -> bytes:
        """The encoder's last frames; lameenc refuses to flush an encoder never given audio."""
        return self._encoder.flush() if self._fed else b""

    def _close_file(self) -> None:
        if self._file is not None:
            try:
                self._file.close()
            except OSError:  # a lost drive may fail even to close
                pass
        self._file = None

    def _tell(self, kind: str, message: str) -> None:
        self._notify(SavingNotice(kind, message, AUDIO))
