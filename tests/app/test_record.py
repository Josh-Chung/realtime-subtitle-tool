"""--record: the PC-test recordings, both sources in step (RE4, CA4)."""

import re
import threading
import time
import wave

import numpy as np

from realtime_subtitles.app import record
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice

SPEAKERS = AudioDevice("Speakers (Interface) [Loopback]", LOOPBACK, 2, 48000, True, 1)
INTERFACE = AudioDevice("Analogue 1 + 2 (Interface)", INPUT, 2, 48000, True, 2)


def stereo(left, right):
    return np.column_stack([left, right]).astype(np.float32).ravel()


class ScriptedStream:
    """Hands over its chunks one read at a time, then nothing (quiet loopback)."""

    def __init__(self, *chunks):
        self.chunks = list(chunks)

    def get_read_available(self):
        return len(self.chunks[0]) // 2 if self.chunks else 0

    def read(self, frames, exception_on_overflow=True):
        return self.chunks.pop(0).tobytes()

    def stop_stream(self):
        pass

    def close(self):
        pass


class FakeAudio:
    def __init__(self, streams, refuse_index=None):
        self.streams = streams
        self.refuse_index = refuse_index

    def open(self, **kwargs):
        if kwargs["input_device_index"] == self.refuse_index:
            raise OSError("Device unavailable")
        return self.streams[kwargs["input_device_index"]]


def read_wav(path):
    with wave.open(str(path), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        return wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), samples


def test_the_microphone_file_holds_input_1_only(tmp_path):
    audio = FakeAudio({1: ScriptedStream(), 2: ScriptedStream(stereo(np.full(4800, 0.5), np.full(4800, -0.5)))})
    record.record_sources(audio, [SPEAKERS, INTERFACE], 0.2, tmp_path, stamp="t")
    rate, channels, width, samples = read_wav(tmp_path / "t_microphone.wav")
    assert (rate, channels, width, len(samples)) == (48000, 1, 2, 4800)
    assert np.all(samples == round(0.5 * 32767))


def test_quiet_pc_audio_is_filled_with_silence_to_the_full_length(tmp_path):
    audio = FakeAudio({1: ScriptedStream(stereo(np.full(480, 0.25), np.full(480, 0.25))), 2: ScriptedStream()})
    record.record_sources(audio, [SPEAKERS, INTERFACE], 0.3, tmp_path, stamp="t")
    _, _, _, samples = read_wav(tmp_path / "t_pc_audio.wav")
    assert 0.3 * 48000 <= len(samples) < 0.45 * 48000
    assert np.all(samples[:480] == round(0.25 * 32767)) and not samples[480:].any()


def test_stopping_early_keeps_valid_files(tmp_path):
    stop = threading.Event()
    stop.set()
    started = time.monotonic()
    record.record_sources(FakeAudio({1: ScriptedStream(), 2: ScriptedStream()}), [SPEAKERS, INTERFACE], 30, tmp_path, stop=stop, stamp="t")
    assert time.monotonic() - started < 2
    assert read_wav(tmp_path / "t_microphone.wav")[:3] == (48000, 1, 2)
    assert read_wav(tmp_path / "t_pc_audio.wav")[:3] == (48000, 1, 2)


def test_a_source_that_fails_to_open_does_not_stop_the_other(tmp_path):
    audio = FakeAudio({2: ScriptedStream(stereo(np.full(480, 0.5), np.zeros(480)))}, refuse_index=1)
    pc_audio, microphone = record.record_sources(audio, [SPEAKERS, INTERFACE], 0.1, tmp_path, stamp="t")
    assert "Device unavailable" in pc_audio.error and pc_audio.path is None
    assert microphone.error == "" and microphone.frames == 480


def test_files_are_named_like_session_files_so_git_ignores_them():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", record.timestamp())


def test_a_nearly_silent_file_is_flagged_so_a_wrong_channel_is_caught_early(tmp_path):
    quiet = record.Recording("Microphone", INTERFACE, "input1", tmp_path / "t.wav", frames=48000, peak=0.0)
    loud = record.Recording("Microphone", INTERFACE, "input1", tmp_path / "t.wav", frames=48000, peak=0.5)
    assert "nearly silent" in record.describe(quiet)
    assert "nearly silent" not in record.describe(loud) and "peak -6 dBFS" in record.describe(loud)


def test_recordings_go_to_the_data_folder_never_into_the_repository(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path))
    assert record.default_folder() == tmp_path / "pc-test"
