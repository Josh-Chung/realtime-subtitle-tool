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
    index is the number used to open it now; it changes when devices are
    plugged in, so a saved choice is always the name (CA1).
    """

    name: str
    kind: str
    channels: int
    sample_rate: int
    is_default: bool
    index: int

    @property
    def display_name(self) -> str:
        """The name without the "[Loopback]" suffix PyAudioWPatch adds."""
        if self.name.endswith(LOOPBACK_SUFFIX):
            return self.name[: -len(LOOPBACK_SUFFIX)]
        return self.name


class DeviceMissing(Exception):
    """The chosen device is not in Windows' list: unplugged, or turned off (CA5)."""


def find_device(devices: list[AudioDevice], kind: str, name: str) -> AudioDevice | None:
    """The device of this kind with this name, found afresh each time (CA1).

    An empty name means Windows' default of that kind (else the first one).
    A named device that is gone returns None: it is reported as disconnected,
    never swapped for another device (CA5).
    """
    of_kind = [device for device in devices if device.kind == kind]
    if name:
        return next((device for device in of_kind if device.display_name == name), None)
    return next((device for device in of_kind if device.is_default), of_kind[0] if of_kind else None)


def list_wasapi_devices(audio=None) -> list[AudioDevice]:
    """Return every WASAPI loopback and recording device, defaults marked.

    audio is a running PyAudio instance to list through, left running;
    without one, a private instance is started and stopped. PortAudio reads
    Windows' device list only when it starts (CA5, audio/host.py).
    """
    import pyaudiowpatch as pyaudio

    own = audio is None
    if own:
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
                    index=int(info["index"]),
                )
            )
        return devices
    finally:
        if own:
            audio.terminate()
