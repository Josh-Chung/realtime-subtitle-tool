"""--capture-test: capture both sources for a few seconds (milestone M1 gate).

PC audio and the microphone are opened together, each read by its own
thread and converted to 16 kHz mono; one failing never stops the other (CA1).
Nothing is kept: only frame counts are reported.
"""

import threading
import time
from dataclasses import dataclass

from realtime_subtitles.audio.capture import CaptureStream
from realtime_subtitles.audio.convert import ALL_CHANNELS, BOTH, INPUT_1, INPUT_2, Resampler, to_mono
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, find_device, list_wasapi_devices

POLL_SECONDS = 0.01  # wait before reading again when nothing is ready
CHOICE_LABELS = {INPUT_1: "Input 1", INPUT_2: "Input 2", BOTH: "Both inputs"}


@dataclass
class CaptureReport:
    label: str
    device: AudioDevice | None
    choice: str
    frames: int = 0
    samples_16k: int = 0
    error: str = ""


def _read_until(stream: CaptureStream, report: CaptureReport, deadline: float) -> None:
    resampler = Resampler(stream.device.sample_rate)
    try:
        while time.monotonic() < deadline:
            frames = stream.read_ready()
            if frames.size == 0:
                time.sleep(POLL_SECONDS)
                continue
            report.frames += frames.size // stream.device.channels
            report.samples_16k += resampler.process(to_mono(frames, stream.device.channels, report.choice)).size
        report.samples_16k += resampler.flush().size
    except OSError as error:  # e.g. the device was unplugged mid-test
        report.error = f"Lost {stream.device.display_name}: {error}"


def run_capture_test(audio, devices: list[AudioDevice], seconds: float, input_channel: str = INPUT_1) -> list[CaptureReport]:
    """Capture PC audio and the default microphone at once for `seconds`."""
    reports = [
        CaptureReport("PC audio", find_device(devices, LOOPBACK, ""), ALL_CHANNELS),
        CaptureReport("Microphone", find_device(devices, INPUT, ""), input_channel),
    ]
    missing = {"PC audio": "No playback device that can be captured", "Microphone": "No recording device found"}
    streams = []
    for report in reports:
        if report.device is None:
            report.error = missing[report.label]
            continue
        try:
            streams.append((CaptureStream(audio, report.device), report))
        except OSError as error:
            report.error = f"Could not open {report.device.display_name}: {error}"
    deadline = time.monotonic() + seconds
    threads = [threading.Thread(target=_read_until, args=(stream, report, deadline)) for stream, report in streams]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for stream, _ in streams:
        stream.close()
    return reports


def describe(report: CaptureReport, seconds: float) -> str:
    """One line per source for the console."""
    if report.error:
        return f"FAIL  {report.label}: {report.error}"
    device = report.device
    channel = f", {CHOICE_LABELS[report.choice]}" if report.choice in CHOICE_LABELS else ""
    line = (
        f"OK    {report.label}: {device.display_name}{channel}, {device.channels} ch at {device.sample_rate} Hz"
        f" -> {report.frames} frames in {seconds:g} s ({report.samples_16k} samples at 16 kHz)"
    )
    if report.frames == 0 and device.kind == LOOPBACK:
        line += "; nothing was playing"
    return line


def capture_command(seconds: float) -> tuple[str, int]:
    """Run the test on this PC's devices; return the report and exit code."""
    import pyaudiowpatch as pyaudio

    devices = list_wasapi_devices()
    audio = pyaudio.PyAudio()
    try:
        reports = run_capture_test(audio, devices, seconds)
    finally:
        audio.terminate()
    return "\n".join(describe(report, seconds) for report in reports), 1 if any(r.error for r in reports) else 0
