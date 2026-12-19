"""The session's audio file: one mixed MP3 (AF1-AF5) in the save folder (SF3).

Reading the MP3 back needs ffmpeg, a development tool that is never shipped
(docs/third-party-licenses.md); without it those checks skip, and say so.
"""

import re
import shutil
import subprocess
import sys
from datetime import datetime

import numpy as np
import pytest

from realtime_subtitles.infra import wording
from realtime_subtitles.output import audio_file
from realtime_subtitles.output.audio_file import (CEILING, FULL_SCALE, LAG_SECONDS, MIN_FREE_BYTES, RATE,
                                                  START_DELAY_SAMPLES, AudioFile, Mixer)
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO

WALL_START = datetime(2026, 12, 8, 14, 3, 9)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg (a dev tool) reads the MP3 back")


def tone(seconds, level=0.5, hertz=440.0):
    return (level * np.sin(2 * np.pi * hertz * np.arange(round(seconds * RATE)) / RATE)).astype(np.float32)


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def probe(path):
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels,bit_rate",
                           "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip()


# --- The mix (AF2, AF3) --------------------------------------------------------------------------

def test_a_stretch_no_source_delivered_is_silence_so_the_mix_keeps_the_session_s_time():
    mixer = Mixer()
    mixer.add(2 * RATE, np.ones(RATE // 2, dtype=np.float32) * 0.25)
    out = mixer.take(3 * RATE)
    assert out.size == 3 * RATE and mixer.position == 3 * RATE
    assert not out[:2 * RATE].any() and np.allclose(out[2 * RATE:2 * RATE + RATE // 2], 0.25)
    assert not out[2 * RATE + RATE // 2:].any()


def test_both_sources_are_mixed_at_their_own_positions_and_the_rest_waits_its_turn():
    mixer = Mixer()
    mixer.add(0, np.full(RATE, 0.25, dtype=np.float32))
    mixer.add(RATE // 2, np.full(RATE, 0.125, dtype=np.float32))
    first = mixer.take(RATE)
    assert np.allclose(first[:RATE // 2], 0.25) and np.allclose(first[RATE // 2:], 0.375)
    assert mixer.furthest == RATE + RATE // 2
    assert np.allclose(mixer.take(RATE + RATE // 2), 0.125)  # the microphone's second half, kept until now


def test_audio_arriving_after_its_time_was_written_is_left_out():
    mixer = Mixer()
    mixer.take(RATE)
    mixer.add(RATE // 2, np.full(RATE, 0.5, dtype=np.float32))  # half of it is too late
    out = mixer.take(2 * RATE)
    assert out.size == RATE and np.allclose(out[:RATE // 2], 0.5) and not out[RATE // 2:].any()


# --- The file (AF2-AF5, SF3) ---------------------------------------------------------------------

class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def open_file(chosen, default, notices, clock, free=10 * MIN_FREE_BYTES, now=lambda: WALL_START):
    audio = AudioFile(chosen, default, WALL_START, notify=notices.append, now=now, clock=clock,
                      free_bytes=lambda folder: free if not callable(free) else free(folder))
    audio.start(clock.now, background=False)
    return audio


def feed(audio, clock, seconds, sources=(PC_AUDIO, MICROPHONE), level=0.1, step=0.5):
    """Deliver each source's audio in real-time steps, writing as the app's thread would."""
    start = round((clock.now - audio_start(audio)) * RATE)
    for index in range(round(seconds / step)):
        at = start + index * round(step * RATE)
        for source in sources:
            audio.add(source, at, np.full(round(step * RATE), level, dtype=np.float32))
        clock.now += step
        audio.write_ready()


def audio_start(audio):
    return audio.session_start


# --- The level (AF2): each source's own, and peaks caught without bending them --------------------
class EncoderTap:
    """Stands in for the MP3 encoder: keeps the exact samples the file would encode."""

    def __init__(self):
        self.pcm = bytearray()

    def encode(self, pcm):
        self.pcm += pcm
        return b""

    def flush(self):
        return b""


def encoded(tmp_path, monkeypatch, sources):
    """The samples the file encodes for these sources, handed over in half-second steps as the app does.

    Sample k is session sample k + START_DELAY_SAMPLES: the encoder's own delay is left out at the start."""
    tap = EncoderTap()
    monkeypatch.setattr(audio_file, "_new_encoder", lambda: tap)
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    step = RATE // 2
    for at in range(0, max(samples.size for samples in sources.values()), step):
        for source, samples in sources.items():
            audio.add(source, at, samples[at:at + step])
        clock.now += 0.5
        audio.write_ready()
    audio.close()
    return np.frombuffer(bytes(tap.pcm), dtype=np.int16).astype(np.float32) / FULL_SCALE


def harmonics_below_the_tone(samples, hertz):
    """How far the 2nd to 8th harmonics sit below the tone itself, in dB."""
    power = np.abs(np.fft.rfft(samples * np.hanning(samples.size))) ** 2
    bins = np.fft.rfftfreq(samples.size, 1 / RATE)

    def near(frequency):
        return power[np.abs(bins - frequency) < 15].sum()

    return 10 * np.log10(near(hertz) / sum(near(hertz * k) for k in range(2, 9)))


def test_the_mix_keeps_each_source_s_own_level_sample_for_sample(tmp_path, monkeypatch):
    video = tone(2.0, level=0.85)  # about -1.4 dBFS: loud, but below the ceiling
    out = encoded(tmp_path, monkeypatch, {PC_AUDIO: video})
    expected = video[START_DELAY_SAMPLES:]
    assert out.size == expected.size and np.allclose(out, expected, atol=2 / FULL_SCALE)  # and in its exact place


def test_peaks_past_the_ceiling_are_turned_down_smoothly_never_bent(tmp_path, monkeypatch):
    video, voice = tone(2.0, level=0.9), tone(2.0, level=0.4)  # together 1.3: past full scale
    out = encoded(tmp_path, monkeypatch, {PC_AUDIO: video, MICROPHONE: voice})
    assert np.abs(out).max() <= CEILING
    steady = out[RATE // 4:RATE // 4 + RATE]
    assert harmonics_below_the_tone(steady, 440.0) > 40  # bending a waveform adds harmonics, heard as a harsh buzz


def test_deep_bass_past_the_ceiling_is_turned_down_without_shaking_the_level(tmp_path, monkeypatch):
    # a 60 Hz cycle outlasts the 5 ms look-ahead, so only the slow release keeps the level from following it
    video, voice = tone(2.0, level=0.9, hertz=60.0), tone(2.0, level=0.4, hertz=60.0)
    out = encoded(tmp_path, monkeypatch, {PC_AUDIO: video, MICROPHONE: voice})
    assert harmonics_below_the_tone(out[RATE // 4:RATE // 4 + RATE], 60.0) > 40


def test_the_level_never_jumps_when_a_loud_passage_starts(tmp_path, monkeypatch):
    each = np.concatenate([tone(1.0, level=0.4), tone(1.0, level=1.0)])  # 0.8 together, then 2.0
    out = encoded(tmp_path, monkeypatch, {PC_AUDIO: each, MICROPHONE: each.copy()})
    heard = 2 * each[START_DELAY_SAMPLES:]
    sounding = np.abs(heard) > 0.2
    assert np.abs(np.diff(out[sounding] / heard[sounding])).max() < 0.05  # a jump in level is a click


def test_two_full_scale_sources_never_pass_the_ceiling(tmp_path, monkeypatch):
    full = np.ones(2 * RATE, dtype=np.float32)
    out = encoded(tmp_path, monkeypatch, {PC_AUDIO: full, MICROPHONE: full.copy()})
    assert np.abs(out).max() <= CEILING < 1.0


def test_off_by_default_so_no_file_is_made():
    from realtime_subtitles.infra.settings import load_defaults

    assert load_defaults()["audio_file"]["enabled"] is False  # AF1; the app opens no AudioFile then (tests/app)


@needs_ffmpeg
def test_one_mp3_named_by_the_session_s_start_speech_quality_mono_16_khz_32_kbps(tmp_path):
    clock, notices = Clock(), []
    audio = open_file(tmp_path, tmp_path / "default", notices, clock)
    feed(audio, clock, 4.0)
    audio.close()
    assert [path.name for path in tmp_path.iterdir() if path.is_file()] == ["2026-12-08_14-03.mp3"]
    assert probe(tmp_path / "2026-12-08_14-03.mp3") == "16000,1,32000" and notices == []


@needs_ffmpeg
def test_the_file_s_length_matches_the_session_s_even_when_no_source_delivered_anything(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    for _ in range(20):  # 10 s: loopback silent, microphone unplugged (AF3)
        clock.now += 0.5
        audio.write_ready()
    audio.close()
    assert abs(decode(tmp_path / "2026-12-08_14-03.mp3").size / RATE - 10.0) < 0.2  # the gate allows 1 s


@needs_ffmpeg
def test_a_tone_fed_at_a_known_session_time_is_found_within_50_ms_of_it(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    feed(audio, clock, 3.0, level=0.0)
    audio.add(MICROPHONE, 3 * RATE, tone(0.05, hertz=1000.0))  # 50 ms of 1 kHz at exactly 3.000 s
    feed(audio, clock, 3.0, level=0.0)
    audio.close()
    decoded = decode(tmp_path / "2026-12-08_14-03.mp3")
    found = int(np.argmax(np.abs(decoded) > 0.1))
    assert abs(found - 3 * RATE) <= 0.05 * RATE, f"the tone is at {found / RATE:.3f} s"


@needs_ffmpeg
def test_two_full_scale_sources_do_not_clip_in_the_file_either(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    for index in range(6):
        for source in (PC_AUDIO, MICROPHONE):
            audio.add(source, index * RATE // 2, tone(0.5, level=1.0))
        clock.now += 0.5
        audio.write_ready()
    audio.close()
    assert np.abs(decode(tmp_path / "2026-12-08_14-03.mp3")).max() <= 1.0


def test_audio_is_written_and_flushed_every_write_while_it_lags_the_clock_by_one_second(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    path, sizes = tmp_path / "2026-12-08_14-03.mp3", []
    for _ in range(6):
        feed(audio, clock, 0.5)
        sizes.append(path.stat().st_size)  # on disk now: a crash keeps it (AF4)
    assert sizes[0] == 0 or sizes[0] < sizes[-1]
    assert all(later > earlier for earlier, later in zip(sizes[1:], sizes[2:]))
    assert audio.written_until == round(2.0 * RATE)  # one second behind the clock
    assert LAG_SECONDS == 1.0


@needs_ffmpeg
def test_audio_arriving_up_to_a_second_late_still_lands_in_its_place(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    clock.now += 2.0
    audio.write_ready()
    audio.add(MICROPHONE, RATE, tone(0.05, hertz=1000.0))  # said at 1.0 s, delivered at 2.0 s
    clock.now += 2.0
    audio.write_ready()
    audio.close()
    decoded = decode(tmp_path / "2026-12-08_14-03.mp3")
    found = int(np.argmax(np.abs(decoded) > 0.1))
    assert decoded.max() > 0.1 and abs(found - RATE) <= 0.05 * RATE


def test_switched_off_mid_session_the_file_ends_where_saving_stopped_and_takes_no_more(tmp_path):
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    feed(audio, clock, 2.0)
    audio.close()
    size = (tmp_path / "2026-12-08_14-03.mp3").stat().st_size
    assert audio.written_until == 2 * RATE
    feed(audio, clock, 1.0)  # the capture threads go on until the session stops
    audio.close()  # and the coordinator closes it again at Stop
    assert (tmp_path / "2026-12-08_14-03.mp3").stat().st_size == size


def test_audio_given_after_closing_is_not_kept(tmp_path):
    import weakref

    audio = open_file(tmp_path, tmp_path / "default", [], Clock())
    audio.close()  # switched off mid-session: the capture threads go on handing audio over until Stop
    late = np.full(RATE, 0.1, dtype=np.float32)
    held = weakref.ref(late)
    audio.add(PC_AUDIO, 0, late)
    del late
    assert held() is None  # an hour of it would be about 230 MB


def test_low_disk_space_stops_audio_saving_with_a_notice_and_takes_no_more(tmp_path):
    clock, notices, free = Clock(), [], {"bytes": 10 * MIN_FREE_BYTES}
    audio = open_file(tmp_path, tmp_path / "default", notices, clock, free=lambda folder: free["bytes"])
    feed(audio, clock, 2.0)
    free["bytes"] = MIN_FREE_BYTES - 1
    feed(audio, clock, 1.0)
    size = (tmp_path / "2026-12-08_14-03.mp3").stat().st_size
    feed(audio, clock, 1.0)
    audio.close()
    assert [(notice.kind, notice.name) for notice in notices] == [(SAVING_STOPPED, "audio")]
    assert "1 GB" in notices[0].message and "Subtitles continue" in notices[0].message
    assert (tmp_path / "2026-12-08_14-03.mp3").stat().st_size == size and size > 0  # what was written stays


def test_too_little_space_at_start_saves_no_audio(tmp_path):
    notices = []
    audio = open_file(tmp_path, tmp_path / "default", notices, Clock(), free=MIN_FREE_BYTES // 2)
    audio.close()
    assert [notice.kind for notice in notices] == [SAVING_STOPPED] and audio.folder is None
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize("problem", ["too little space", "no folder"])
def test_the_notice_that_audio_saving_stopped_speaks_the_interface_s_language(tmp_path, problem):
    wording.use(wording.SIMPLIFIED)
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    notices = []
    if problem == "too little space":
        audio = open_file(tmp_path, blocked, notices, Clock(), free=MIN_FREE_BYTES // 2)
    else:
        audio = open_file(tmp_path / "missing", blocked, notices, Clock())
    audio.close()
    assert [notice.kind for notice in notices] == [SAVING_STOPPED]
    assert re.search("[\u4e00-\u9fff]", notices[0].message)  # it was looked up: Chinese, not English


def test_a_missing_folder_sends_the_audio_to_the_default_folder_with_a_notice(tmp_path):
    chosen, default, notices = tmp_path / "unplugged drive", tmp_path / "default", []
    audio = open_file(chosen, default, notices, Clock())
    audio.close()
    assert not chosen.exists() and (default / "2026-12-08_14-03.mp3").is_file()
    assert [(notice.kind, notice.name) for notice in notices] == [(SAVING_MOVED, "audio")]


class LosableFile:
    """A file on a drive that can be pulled out."""

    def __init__(self, real, drive):
        self._real, self._drive = real, drive

    def write(self, data):
        if self._drive["lost"]:
            raise OSError("The device is not ready")
        return self._real.write(data)

    def flush(self):
        if self._drive["lost"]:
            raise OSError("The device is not ready")
        self._real.flush()

    def close(self):
        self._real.close()


@needs_ffmpeg
def test_a_folder_lost_mid_session_moves_audio_to_a_new_file_named_and_timed_from_the_move(tmp_path, monkeypatch):
    chosen, default, notices, drive = tmp_path / "usb", tmp_path / "default", [], {"lost": False}
    chosen.mkdir()
    real_create = audio_file._create
    monkeypatch.setattr(audio_file, "_create",
                        lambda path: LosableFile(real_create(path), drive) if path.parent == chosen else real_create(path))
    clock = Clock()
    moved_at = datetime(2026, 12, 8, 14, 20, 5)
    audio = open_file(chosen, default, notices, clock, now=lambda: moved_at)
    feed(audio, clock, 4.0, level=0.01)  # quiet, so only the tone below is found
    kept = (chosen / "2026-12-08_14-03.mp3").stat().st_size
    drive["lost"] = True
    feed(audio, clock, 0.5, level=0.0)
    audio.add(PC_AUDIO, round(4.5 * RATE), tone(0.05, hertz=1000.0))  # at 4.5 s: after the move
    feed(audio, clock, 3.0, level=0.0)
    audio.close()
    assert (chosen / "2026-12-08_14-03.mp3").stat().st_size == kept  # the flushed part stays
    assert [path.name for path in default.iterdir()] == ["2026-12-08_14-20.mp3"]
    assert [(notice.kind, notice.name) for notice in notices] == [(SAVING_MOVED, "audio")]
    moved_from = round((4.0 - LAG_SECONDS) * RATE)  # the first audio the lost drive did not take goes on there
    decoded = decode(default / "2026-12-08_14-20.mp3")
    found = int(np.argmax(np.abs(decoded) > 0.1))
    assert abs(found - (round(4.5 * RATE) - moved_from)) <= 0.05 * RATE  # its times count from the move


def test_a_folder_lost_in_the_last_write_still_takes_no_audio_after_closing(tmp_path, monkeypatch):
    import weakref

    chosen, drive = tmp_path / "usb", {"lost": False}
    chosen.mkdir()
    real_create = audio_file._create
    monkeypatch.setattr(audio_file, "_create",
                        lambda path: LosableFile(real_create(path), drive) if path.parent == chosen else real_create(path))
    clock = Clock()
    audio = open_file(chosen, tmp_path / "default", [], clock)
    feed(audio, clock, 2.0)
    drive["lost"] = True
    audio.close()  # the last write moves to the default folder
    late = np.full(RATE, 0.1, dtype=np.float32)
    held = weakref.ref(late)
    audio.add(PC_AUDIO, 2 * RATE, late)
    del late
    assert held() is None


def test_a_line_is_the_transcript_s_business(tmp_path):
    audio = open_file(tmp_path, tmp_path / "default", [], Clock())
    audio.write(object())  # the coordinator hands every sink its lines; the audio file takes none
    audio.close()


KILLED_RECORDER = """
import sys, time
import numpy as np
from datetime import datetime
from pathlib import Path
from realtime_subtitles.output.audio_file import AudioFile, RATE
folder = Path(sys.argv[1])
audio = AudioFile(folder, folder, datetime(2026, 12, 8, 14, 3, 9), free_bytes=lambda folder: 10 ** 12)
start = time.monotonic()
audio.start(start)
sent = 0
while True:
    due = round((time.monotonic() - start) * RATE)
    if due > sent:
        audio.add("pc_audio", sent, np.full(due - sent, 0.1, dtype=np.float32))
        sent = due
    if time.monotonic() - start >= 4.0 and not getattr(audio, "told", False):
        audio.told = True
        print("recording", flush=True)
    time.sleep(0.02)
"""


@needs_ffmpeg
def test_a_process_killed_mid_session_leaves_a_file_that_plays_to_within_2_seconds_of_the_kill(tmp_path):
    recorder = subprocess.Popen([sys.executable, "-c", KILLED_RECORDER, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        assert recorder.stdout.readline().strip() == "recording"
    finally:
        recorder.kill()  # at about 4.0 s into the session
        recorder.wait()
    played = decode(tmp_path / "2026-12-08_14-03.mp3").size / RATE
    assert played >= 4.0 - 2.0, f"the file plays {played:.2f} s"


class StalledFile:
    """A disk that is waking up: each write waits until it is let go."""

    def __init__(self, real, woken):
        self._real, self._woken = real, woken

    def write(self, data):
        self._woken.wait(5.0)
        return self._real.write(data)

    def flush(self):
        self._real.flush()

    def close(self):
        self._real.close()


def test_a_slow_disk_never_holds_up_the_capture_threads(tmp_path, monkeypatch):
    import threading
    import time

    woken = threading.Event()
    real_create = audio_file._create
    monkeypatch.setattr(audio_file, "_create", lambda path: StalledFile(real_create(path), woken))
    clock = Clock()
    audio = open_file(tmp_path, tmp_path / "default", [], clock)
    for source in (PC_AUDIO, MICROPHONE):
        audio.add(source, 0, np.full(3 * RATE, 0.1, dtype=np.float32))
    clock.now += 3.0
    writer = threading.Thread(target=audio.write_ready)
    writer.start()  # it encodes, then waits on the disk
    time.sleep(0.2)
    started = time.monotonic()
    audio.add(PC_AUDIO, 3 * RATE, np.full(RATE // 2, 0.1, dtype=np.float32))  # a capture thread hands over more
    took = time.monotonic() - started
    woken.set()
    writer.join()
    audio.close()
    assert took < 0.05, f"handing over audio waited {took:.2f} s on the disk"  # its device buffer would overflow
