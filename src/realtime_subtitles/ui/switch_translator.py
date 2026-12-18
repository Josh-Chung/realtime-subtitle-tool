"""The switch window (B2): offered once Microsoft's free limit pauses translation.

It lists each paid provider the user can switch to, with its estimated cost
an hour and the assumption behind it, at the user's own model and price
where set (TR7). Nothing switches until the user clicks one provider's
Switch, and nothing is spent before then; "Not now" leaves translation
paused while the original subtitles continue. A provider with no key kept
says where to add one; an unverified preset is never offered (B4); Custom is
offered once its base URL and model are set. It reads the settings and keys
afresh each time it opens.
"""

import types

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton

from realtime_subtitles.infra.wording import t
from realtime_subtitles.translation.keys import PROVIDERS, load_key, provider_label
from realtime_subtitles.translation.presets import PRESETS, hourly_cost, prices_with
from realtime_subtitles.translation.quota import MICROSOFT
from realtime_subtitles.ui.settings_parts import HelpText, Page, style_sheet
from realtime_subtitles.ui.settings_translation import CLAUDE, CUSTOM, cost_note, per_hour, sources_on
from realtime_subtitles.ui.tray import APP_NAME, app_icon


class SwitchTranslatorWindow(Page):
    chosen = Signal(str)  # the provider the user clicked

    def __init__(self, settings: dict, keys=None):
        super().__init__()
        self.setWindowFlag(Qt.WindowType.Window)
        self.setWindowTitle(t("Switch translator - {app}", app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(style_sheet())
        self._settings = settings  # the app's own, so each open sees the latest choices
        self.keys = keys or types.SimpleNamespace(load=load_key)
        self.group(t("Free translation limit reached"))
        self.full_row(HelpText(t("Translation is paused until next month; the original subtitles continue. You can "
                                 "switch to a paid provider now: it translates from the next line, and costs only what "
                                 "it translates.")))
        self.costs, self.switches, self.key_notes, self._rows = {}, {}, {}, {}
        for provider in PROVIDERS:
            if provider == MICROSOFT or (provider in PRESETS and not PRESETS[provider].source):
                continue  # the free one is what ran out; an unverified preset is never offered (B4)
            self.costs[provider], self.switches[provider] = QLabel(), QPushButton(t("Switch"))
            self.row(provider_label(provider), self.costs[provider], self.switches[provider])
            holder = self.costs[provider].parentWidget()
            self._rows[provider] = (holder, self._form.labelForField(holder), self.costs[provider], self.switches[provider])
            self.key_notes[provider] = HelpText()
            self.full_row(self.key_notes[provider])
            self.switches[provider].clicked.connect(lambda checked=False, provider=provider: self._choose(provider))
        self.cost_note = HelpText(cost_note())
        self.full_row(self.cost_note)
        self.not_now = QPushButton(t("Not now"))
        self.row("", self.not_now)
        self.not_now.clicked.connect(self.close)

    def open(self) -> None:
        """Shown with the settings and keys as they are now."""
        self._show()
        self.show()
        self.raise_()
        self.activateWindow()

    def _choose(self, provider: str) -> None:
        self.close()
        self.chosen.emit(provider)

    def _show(self) -> None:
        translator = self._settings["translator"]
        prices = prices_with(translator.get("prices", {}))
        sources = sources_on(self._settings["sources"])
        for provider in self.costs:
            model = translator["models"].get(provider, "") or (PRESETS[provider].model if provider in PRESETS else "")
            offered = provider != CUSTOM or bool(model and translator["base_url"])
            for widget in self._rows[provider]:
                widget.setVisible(offered)
            cost = hourly_cost(model, sources, prices) if model else None
            self.costs[provider].setText(f"{model}: {per_hour(cost, sources)}" if cost is not None
                                         else t("{model}: no price known", model=model))
            kept = bool(self._kept(provider))
            self.switches[provider].setEnabled(kept or provider == CLAUDE)
            claude_note = t("No key kept: add one in Settings, Translation, or Claude uses the Claude SDK's own sign-in.")
            note = "" if kept or not offered else (claude_note if provider == CLAUDE
                                                   else t("No key kept: add one in Settings, Translation."))
            self.key_notes[provider].say(note)

    def _kept(self, provider: str) -> str:
        try:
            return self.keys.load(provider)
        except Exception:  # Credential Manager can refuse: then no key is kept, as far as this window knows
            return ""
