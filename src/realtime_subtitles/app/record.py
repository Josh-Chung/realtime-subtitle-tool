"""--record: the PC-test recordings (audio-and-recognition.md RE4).

Records PC audio and the microphone at once, each to its own WAV at the
device's own sample rate, mono, 16-bit, with the same channel choice the live
pipeline makes (CA2) -- so --decode-wav later hears what the app would have
heard. PC audio is kept in step with the clock by the silence watchdog (CA4).
While PC audio plays, the microphone also picks it up through the speakers:
that is the echo guard's tuning data (CA6).

These files hold the user's own voice. They are made only when the user runs
this command, kept only as the test set, saved by default in the data
folder's pc-test/ (never inside the repository), and never sent anywhere (B1).
"""

import math
import queue
import threading
import time
import wave
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from realtime_subtitles.app.capture_test import CHOICE_LABELS, POLL_SECONDS
from realtime_subtitles.audio.capture import CaptureStream
from realtime_subtitles.audio.convert import ALL_CHANNELS, INPUT_1, to_mono
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, find_device, list_wasapi_devices
from realtime_subtitles.audio.watchdog import silence_frames_needed
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO

WAIT_SECONDS = 0.2  # how often the main thread looks up, so Ctrl+C is noticed
SILENT_PEAK = 0.001  # -60 dBFS: speech or music never peaks this low
LOST_ALLOWED_SECONDS = 0.1  # a microphone delivers all the time; more missing than this was dropped


@dataclass
class Recording:
    label: str
    device: AudioDevice | None
    choice: str
    path: Path | None = None
    frames: int = 0
    peak: float = 0.0
    error: str = ""


def default_folder() -> Path:
    """pc-test/ inside the data folder (RTS_DATA_DIR, else AppData)."""
    return data_root() / "pc-test"


def timestamp() -> str:
    """Start time in the session-file style, which .gitignore also blocks."""
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _write(wav: wave.Wave_write, recording: Recording, mono: np.ndarray) -> None:
    if mono.size == 0:
        return
    wav.writeframes(np.clip(np.round(mono * 32767), -32767, 32767).astype("<i2").tobytes())
    recording.frames += mono.size
    recording.peak = max(recording.peak, float(np.abs(mono).max()))


def _write_queued(chunks: queue.Queue, wav: wave.Wave_write, recording: Recording) -> None:
    """Write chunks until None arrives. A disk can stall for seconds (a USB
    hard disk waking up); only this thread waits, never the listening one."""
    failed = False
    while (mono := chunks.get()) is not None:
        if failed:
            continue
        try:
            _write(wav, recording, mono)
        except OSError as error:  # e.g. a full or unplugged disk
            failed = True
            recording.error = f"Could not write {recording.path.name}: {error}"


def _record(stream, recording, wav, stop, started, seconds) -> None:
    device = stream.device
    in_step = device.kind == LOOPBACK  # only loopback goes quiet when idle (CA4)
    chunks = queue.Queue()
    writer = threading.Thread(target=_write_queued, args=(chunks, wav, recording))
    writer.start()
    heard = 0  # frames handed to the writer, which may lag behind
    heard_at = time.monotonic()  # when the device's last packet came, for the watchdog (CA4)

    def keep(mono: np.ndarray) -> None:
        nonlocal heard
        if mono.size:
            chunks.put(mono)
            heard += mono.size

    try:
        while not stop.is_set() and time.monotonic() - started < seconds:
            frames = stream.read_ready()
            if frames.size:
                heard_at = time.monotonic()
                keep(to_mono(frames, device.channels, recording.choice))
                continue
            if in_step:
                now = time.monotonic()
                gap = silence_frames_needed(now - started, heard, device.sample_rate, now - heard_at)
                keep(np.zeros(gap, dtype=np.float32))
            time.sleep(POLL_SECONDS)
        if in_step:  # end on the clock, so both files cover the same time
            elapsed = min(time.monotonic() - started, seconds)
            keep(np.zeros(max(0, round(elapsed * device.sample_rate) - heard), dtype=np.float32))
        else:  # a device that delivers all the time dropped what is missing
            lost = min(time.monotonic() - started, seconds) - heard / device.sample_rate
            if lost > LOST_ALLOWED_SECONDS:
                recording.error = f"lost {lost:.1f} s of sound: the PC was too busy to keep listening"
    except OSError as error:  # e.g. unplugged: keep what was recorded
        recording.error = f"Lost {device.display_name}: {error}"
    finally:
        chunks.put(None)
        writer.join()


def record_sources(audio, devices, seconds, folder, stop=None, stamp=None, input_channel=INPUT_1, on_start=None) -> tuple[Recording, Recording]:
    """Record PC audio and the default microphone until `seconds` pass or `stop` is set.

    on_start() is called the moment listening begins -- opening the devices
    takes a while, and speech before it is not recorded. Ctrl+C also stops
    early; the files are closed properly either way.
    """
    stop = stop or threading.Event()
    stamp = stamp or timestamp()
    recordings = (
        Recording("PC audio", find_device(devices, LOOPBACK, ""), ALL_CHANNELS),
        Recording("Microphone", find_device(devices, INPUT, ""), input_channel),
    )
    missing = {"PC audio": "No playback device that can be captured", "Microphone": "No recording device found"}
    opened = []
    for recording, source in zip(recordings, (PC_AUDIO, MICROPHONE)):
        if recording.device is None:
            recording.error = missing[recording.label]
            continue
        try:
            stream = CaptureStream(audio, recording.device)
        except OSError as error:
            recording.error = f"Could not open {recording.device.display_name}: {error}"
            continue
        Path(folder).mkdir(parents=True, exist_ok=True)
        recording.path = Path(folder) / f"{stamp}_{source}.wav"
        wav = wave.open(str(recording.path), "wb")
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(recording.device.sample_rate)
        opened.append((stream, recording, wav))
    started = time.monotonic()
    if on_start:
        on_start()
    threads = [threading.Thread(target=_record, args=(*item, stop, started, seconds)) for item in opened]
    for thread in threads:
        thread.start()
    try:
        for thread in threads:
            while thread.is_alive():
                thread.join(WAIT_SECONDS)
    except KeyboardInterrupt:
        stop.set()
        for thread in threads:
            thread.join()
    finally:
        for stream, _, wav in opened:
            stream.close()
            wav.close()
    return recordings


def describe(recording: Recording) -> str:
    """One line per file for the console."""
    if recording.error and recording.path is None:
        return f"FAIL  {recording.label}: {recording.error}"
    device = recording.device
    channel = f", {CHOICE_LABELS[recording.choice]}" if recording.choice in CHOICE_LABELS else ""
    peak = f"peak {20 * math.log10(recording.peak):.0f} dBFS" if recording.peak > 0 else "no sound"
    line = (
        f"{'FAIL' if recording.error else 'OK  '}  {recording.label}: {device.display_name}{channel}"
        f" -> {recording.path} ({recording.frames / device.sample_rate:.1f} s, {peak})"
    )
    if recording.peak < SILENT_PEAK:
        hint = "was anything playing?" if device.kind == LOOPBACK else "check the input channel and the gain"
        line += f"; nearly silent -- {hint}"
    if recording.error:
        line += f"; {recording.error}"
    return line


def record_command(seconds: float, folder: Path, on_start=None) -> tuple[str, int]:
    """Record on this PC's devices; return the report and exit code."""
    import pyaudiowpatch as pyaudio

    devices = list_wasapi_devices()
    audio = pyaudio.PyAudio()
    try:
        recordings = record_sources(audio, devices, seconds, folder, on_start=on_start)
    finally:
        audio.terminate()
    return "\n".join(describe(r) for r in recordings), 1 if any(r.error for r in recordings) else 0
