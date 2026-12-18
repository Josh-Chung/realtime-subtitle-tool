"""The microphone level meter (CA2): the chosen input, read on its own thread, shown as a bar and words.

The device is opened through its own AudioHost in shared mode, read-only
(B3), and let go -- device and PortAudio both -- the moment the meter stops.
The meter runs only while no session runs: PortAudio counts its start-ups,
so a meter holding one during a session would keep the session's restart
from seeing a device change (CA5).
"""

import threading
import time
from typing import Callable

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from realtime_subtitles.audio.convert import ALL_CHANNELS, to_mono
from realtime_subtitles.audio.devices import INPUT
from realtime_subtitles.audio.level import CLIPPING, FLOOR_DBFS, GOOD, QUIET, QUIET_DBFS, LevelMeter
from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.settings_parts import HAIRLINE, measure, settings_font

READ_SECONDS = 0.05  # how often the meter reads: fast enough to follow speech
def hints() -> dict[str, str]:
    """What each level says beneath the meter, in the interface's language (issue #5)."""
    return {
        GOOD: t("Good level."),
        QUIET: t("Too quiet: speak, or turn the gain up on the interface."),
        CLIPPING: t("Clipping: turn the gain down on the interface."),
    }


def _audio_host():
    from realtime_subtitles.audio.host import AudioHost

    return AudioHost()


class MicLevel(QObject):
    """Lives on the GUI thread; its readings arrive there as signals."""

    reading = Signal(float, str)  # the level in dBFS, and the hint
    problem = Signal(str)

    def __init__(self, make_host: Callable = _audio_host, clock: Callable[[], float] = time.monotonic):
        super().__init__()
        self._make_host, self._clock = make_host, clock
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()

    def start(self, name: str, channel: str) -> None:
        """Read this microphone ("" = Windows' default) on this input channel, until stop()."""
        self.stop()
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(name, channel, self._stopping), name="level-meter", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self._stopping.set()
            self._thread.join()
            self._thread = None

    def _run(self, name: str, channel: str, stopping: threading.Event) -> None:
        host = stream = None
        try:
            host = self._make_host()
            stream = host.opener(INPUT, name)()
            meter, channels = LevelMeter(), stream.device.channels
            while not stopping.is_set():
                frames = stream.read_ready()
                if len(frames):
                    meter.add(to_mono(frames, channels, channel if channels > 1 else ALL_CHANNELS), self._clock())
                    self.reading.emit(meter.level(), meter.hint(self._clock()))
                stopping.wait(READ_SECONDS)
        except Exception as error:  # the device can refuse in many ways; the settings window must stay up
            self.problem.emit(t("The microphone can't be read: {error}", error=error))
        finally:
            if stream is not None:
                stream.close()
            if host is not None:
                host.close()


class LevelBar(QWidget):
    """The level as a filled bar, with a hairline at the "too quiet" mark."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = FLOOR_DBFS
        self.setFixedSize(measure() // 2, QFontMetrics(settings_font("body")).ascent())

    @staticmethod
    def _share(level: float) -> float:
        return min(1.0, max(0.0, (level - FLOOR_DBFS) / -FLOOR_DBFS))

    def fill(self) -> float:
        return self._share(self._level)

    def set_level(self, level: float) -> None:
        self._level = level
        self.update()

    def paintEvent(self, event) -> None:
        colors, radius = theme.settings_colors(), tokens.RADII["radius_small"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QRectF(self.rect())
        painter.setBrush(QColor(colors["surface_control"]))
        painter.drawRoundedRect(track, radius, radius)
        painter.setBrush(QColor(colors["accent_control"]))
        painter.drawRoundedRect(QRectF(track.x(), track.y(), track.width() * self.fill(), track.height()), radius, radius)
        mark = track.x() + track.width() * self._share(QUIET_DBFS)
        painter.fillRect(QRectF(mark, track.y(), HAIRLINE, track.height()), QColor(colors["text_help"]))
        painter.end()
