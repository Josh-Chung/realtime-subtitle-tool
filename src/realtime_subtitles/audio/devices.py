"""Audio device listing through WASAPI (audio-and-recognition.md CA1, CA3).

Listing reads device information only: it opens no stream and changes no
device setting (B3).
"""

from dataclasses import dataclass

LOOPBACK = "loopback"
INPUT = "input"
LOOPBACK_SUFFIX = " [Loopback]"


@dataclass(frozen=True)
class AudioDevice:
    """One WASAPI device as the tool sees it.

    kind is LOOPBACK (a playback device captured as PC audio) or INPUT (a
    recording device). is_default marks Windows' default for that kind.
    """

    name: str
    kind: str
    channels: int
    sample_rate: int
    is_default: bool

    @property
    def display_name(self) -> str:
        """The name without the "[Loopback]" suffix PyAudioWPatch adds."""
        if self.name.endswith(LOOPBACK_SUFFIX):
            return self.name[: -len(LOOPBACK_SUFFIX)]
        return self.name


def list_wasapi_devices() -> list[AudioDevice]:
    """Return every WASAPI loopback and recording device, defaults marked."""
    import pyaudiowpatch as pyaudio

    audio = pyaudio.PyAudio()
    try:
        wasapi = audio.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_input = wasapi["defaultInputDevice"]
        try:
            default_loopback = audio.get_default_wasapi_loopback()["index"]
        except (OSError, LookupError):
            default_loopback = None
        devices = []
        for position in range(wasapi["deviceCount"]):
            info = audio.get_device_info_by_host_api_device_index(wasapi["index"], position)
            if info["isLoopbackDevice"]:
                kind, is_default = LOOPBACK, info["index"] == default_loopback
            elif info["maxInputChannels"] > 0:
                kind, is_default = INPUT, info["index"] == default_input
            else:
                continue
            devices.append(
                AudioDevice(
                    name=info["name"],
                    kind=kind,
                    channels=int(info["maxInputChannels"]),
                    sample_rate=int(info["defaultSampleRate"]),
                    is_default=is_default,
                )
            )
        return devices
    finally:
        audio.terminate()
