"""The Qt adapter: the session's UI queue, drained on the GUI thread (D3).

The session's threads only ever put items on a plain queue; nothing on them
touches Qt. A timer on the GUI thread empties the queue every UI_PUMP_MS,
hands each item to the subtitle model and repaints the window once per
tick, however many items came -- partials can arrive faster than the eye
follows, and the model keeps only each source's newest. Notices (a stream,
the translator, the save folder) also go to on_notice, so the app can show
them beyond the window, in the tray. A lookup's states (#7) go to on_lookup
only: the popup shows them, the subtitles never do.
"""

import queue

from PySide6.QtCore import QObject, QTimer

from realtime_subtitles.app.lookups import LookupState
from realtime_subtitles.output.save_folder import SavingNotice
from realtime_subtitles.pipeline.stream_worker import StreamNotice
from realtime_subtitles.translation.translator import TranslationNotice

UI_PUMP_MS = 40  # 25 times a second: smooth to the eye, and far below one recognizer chunk
_NOTICES = (StreamNotice, TranslationNotice, SavingNotice)


class UiPump(QObject):
    """Lives on the GUI thread."""

    def __init__(self, ui_queue: queue.Queue, model, window, on_notice=None, on_lookup=None):
        super().__init__()
        self._queue, self._model, self._window, self._on_notice = ui_queue, model, window, on_notice
        self._on_lookup = on_lookup
        self._timer = QTimer(self, interval=UI_PUMP_MS)
        self._timer.timeout.connect(self.drain)

    def drain(self) -> int:
        """Hand every waiting item to the model; repaint once if any came. Returns how many."""
        count = subtitles = 0
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            count += 1
            if isinstance(item, LookupState):
                if self._on_lookup is not None:
                    self._on_lookup(item)
                continue
            subtitles += 1
            self._model.handle(item)
            if self._on_notice is not None and isinstance(item, _NOTICES):
                self._on_notice(item)
        if subtitles:
            self._window.refresh()
        return count

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
