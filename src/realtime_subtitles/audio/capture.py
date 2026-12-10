"""Read-only capture of one device (CA1, CA3; decision D1).

The device is opened in WASAPI shared mode -- no host-API stream info is
passed, which is the only way to ask for exclusive mode -- at the device's
own rate and channel count. No device setting is ever changed (B3).
PortAudio hands this process float32 samples; converting them is the tool's
own business, not the device's.
"""

import numpy as np
import pyaudiowpatch as pyaudio

from realtime_subtitles.audio.devices import AudioDevice

POLL_SECONDS = 0.01  # wait before reading again when nothing is ready


class CaptureStream:
    """One open device, read without callbacks (D1).

    read_ready() never waits: WASAPI loopback delivers nothing while nothing
    plays (CA4), so a read that waited could hang the stream's thread.
    """

    def __init__(self, audio, device: AudioDevice):
        self.device = device
        self._stream = audio.open(
            format=pyaudio.paFloat32,
            channels=device.channels,
            rate=device.sample_rate,
            input=True,
            input_device_index=device.index,
        )

    def read_ready(self) -> np.ndarray:
        """The interleaved float32 frames ready now; empty when none are."""
        frames = self._stream.get_read_available()
        if frames <= 0:
            return np.zeros(0, dtype=np.float32)
        # Overflow (this reader fell behind) is not an error worth a crash;
        # the backlog is measured after conversion (RE7).
        raw = self._stream.read(frames, exception_on_overflow=False)
        return np.frombuffer(raw, dtype=np.float32).copy()

    def close(self) -> None:
        """Release the device, so Windows shows it as unused (SE3)."""
        self._stream.stop_stream()
        self._stream.close()
