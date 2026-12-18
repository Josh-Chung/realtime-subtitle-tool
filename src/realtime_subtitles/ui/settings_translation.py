"""The settings window's Translation page: the provider, its key, this month's usage, and the cost.

Microsoft's free tier is the default (TR4); a paid provider is used only once
the user picks it here, and the tool never switches by itself (B2). A preset
that could not be verified is listed but cannot be picked (B4). A key is kept
in Windows Credential Manager, shown masked, and never travels as a setting
(TR9); Test sends the two fixed test lines -- never speech (B1) -- off the GUI
thread and quotes the replies. Usage is this month's count (TR7); every
provider's hourly cost is an estimate with its assumption stated, at the
preset's price or the user's own, kept per model.
"""

import threading
import types
from typing import Callable

from PySide6.QtCore import QLocale, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton

from realtime_subtitles.app.translate import translate_test_command, usage_file
from realtime_subtitles.infra.wording import t
from realtime_subtitles.translation.keys import PROVIDERS, load_key, masked, provider_label, save_key
from realtime_subtitles.translation.presets import (INPUT_TOKENS_PER_FINAL, OUTPUT_TOKENS_PER_FINAL, PRESETS, PRICES,
                                                    FINALS_PER_HOUR, hourly_cost, prices_with)
from realtime_subtitles.translation.quota import FREE_CHARACTERS, MICROSOFT, WARN_SHARE, Usage
from realtime_subtitles.ui.settings_parts import Choice, HelpText, Page, WarningText, measure

CUSTOM, CLAUDE = "custom", "claude"
MAX_PRICE = 10_000.0  # $ per million tokens: far above any listed price, so only a typing slip is refused
PRICE_DECIMALS = 4


def _usage() -> Usage:
    return Usage(usage_file())


def sources_on(sources: dict) -> int:
    """How many sources are on: the paid estimate counts each one's lines (TR7)."""
    return sum(bool(on) for on in sources.values())


def per_hour(cost: float, sources: int) -> str:
    """The hourly estimate, a whole phrase for each count of sources on (issue #5)."""
    return {0: t("about ${cost:.3f} an hour with no source on", cost=cost),
            1: t("about ${cost:.3f} an hour with one source on", cost=cost),
            2: t("about ${cost:.3f} an hour with both sources on", cost=cost)}[sources]


def cost_note() -> str:
    """What the estimates assume (TR7)."""
    return t("Estimates assume about {finals} finished lines an hour from each source that is on ({both:,} with "
             "both), each about {input} input and {output} output tokens, at the prices each provider's pricing page "
             "listed when this version was built, or your own.", finals=FINALS_PER_HOUR, both=2 * FINALS_PER_HOUR,
             input=INPUT_TOKENS_PER_FINAL, output=OUTPUT_TOKENS_PER_FINAL)


class TranslationPage(Page):
    @property
    def title(self) -> str:
        return t("Translation")
    _tested = Signal(str)  # the test's report, from its thread

    def __init__(self, settings: dict, keys=None, usage: Callable[[], Usage] | None = None,
                 run_test: Callable | None = None):
        super().__init__()
        self._values = {"models": {}, "prices": {}, "base_url": "", "region": "", **settings["translator"]}
        self._sources = dict(settings["sources"])  # the estimate follows them, wherever they are switched
        self.keys = keys or types.SimpleNamespace(load=load_key, save=save_key)
        self._usage, self._run_test = usage or _usage, run_test or translate_test_command
        self._running, self._started = False, ()

        self.group(t("Provider"))
        self.provider_box = Choice()
        for provider in PROVIDERS:
            verified, label = provider == CUSTOM or bool(PRESETS[provider].source), provider_label(provider)
            self.provider_box.addItem(label if verified else t("{provider} (unverified)", provider=label), provider)
            self.provider_box.model().item(self.provider_box.count() - 1).setEnabled(verified)
        self.row(t("Provider"), self.provider_box)
        self.opt_in_note = HelpText(t("Microsoft's free tier is the default. A paid provider is used only once you "
                                      "choose it here; the tool never switches by itself, even when the free limit "
                                      "runs out."))
        self.full_row(self.opt_in_note)
        self.model_edit, self.base_url_edit, self.region_edit = QLineEdit(), QLineEdit(), QLineEdit()
        self.base_url_edit.setPlaceholderText("https://...")
        self._labels = {}
        for key, label, edit in (("model", t("Model"), self.model_edit), ("base_url", t("Base URL"), self.base_url_edit),
                                 ("region", t("Region"), self.region_edit)):
            edit.setMinimumWidth(measure() // 2)
            self.row(label, edit)
            self._labels[key] = self._form.labelForField(edit)
            edit.editingFinished.connect(lambda key=key, edit=edit: self._typed(key, edit.text().strip()))
        self.region_help = HelpText()
        self.full_row(self.region_help)
        self.input_price_edit, self.output_price_edit = QLineEdit(), QLineEdit()
        for edit, hint in ((self.input_price_edit, t("input")), (self.output_price_edit, t("output"))):
            validator = QDoubleValidator(0.0, MAX_PRICE, PRICE_DECIMALS, edit)
            validator.setLocale(QLocale.c())  # a dot, whatever the PC's language
            validator.setNotation(QDoubleValidator.Notation.StandardNotation)
            edit.setValidator(validator)
            edit.setPlaceholderText(hint)
            edit.editingFinished.connect(self._priced)
        self.price_reset = QPushButton(t("Reset"))
        self.row(t("Price"), self.input_price_edit, self.output_price_edit, self.price_reset)
        holder = self.input_price_edit.parentWidget()
        self._price_row = (holder, self._form.labelForField(holder), self.input_price_edit, self.output_price_edit,
                           self.price_reset)
        self.price_note = HelpText()
        self.full_row(self.price_note)
        self.provider_note = HelpText()
        self.full_row(self.provider_note)

        self.group(t("Key"))
        self.kept_key = QLabel()
        self.row(t("Kept key"), self.kept_key)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setMinimumWidth(measure() // 2)
        self.keep_button, self.forget_button = QPushButton(t("Keep key")), QPushButton(t("Forget key"))
        self.row(t("New key"), self.key_edit, self.keep_button)
        self.row("", self.forget_button)
        self.key_note = HelpText()
        self.regions_note = HelpText(t("Providers serve different countries and regions. Check your provider's current "
                                       "list of supported countries before entering a key."))
        self.full_row(self.key_note)
        self.full_row(self.regions_note)
        self.test_button = QPushButton(t("Test"))
        self.row(t("Check"), self.test_button)
        self.test_result = HelpText()
        self.full_row(self.test_result)

        self.group(t("Usage this month"))
        self.usage_line = QLabel()
        self.full_row(self.usage_line)
        self.usage_warning = WarningText()
        self.full_row(self.usage_warning)

        self.group(t("Estimated cost an hour"))
        self.cost_table = QLabel()
        self.full_row(self.cost_table)
        self.cost_note = HelpText(cost_note())
        self.full_row(self.cost_note)

        self._show()
        self.provider_box.currentIndexChanged.connect(lambda index: self._set("provider", self.provider_box.itemData(index)))
        self.keep_button.clicked.connect(self._keep)
        self.forget_button.clicked.connect(lambda: self._save_key(""))
        self.price_reset.clicked.connect(self._reset_price)
        self.test_button.clicked.connect(self._test)
        self._tested.connect(self._show_test)

    # --- what the user does ----------------------------------------------------------

    def _provider(self) -> str:
        return self._values["provider"]

    def _set(self, key: str, value) -> None:
        self._values[key] = value
        self._show()
        self.changed.emit("translator", key, value)

    def _typed(self, key: str, value: str) -> None:
        if key == "model":  # each provider keeps its own; emptied, the preset's again
            provider = self._provider()
            models = {name: model for name, model in self._values["models"].items() if name != provider}
            if value:
                models[provider] = value
            if models != self._values["models"]:
                self._set("models", models)
        elif value != self._values[key]:
            self._set(key, value)

    def _priced(self) -> None:
        """A typed price, kept for the provider's model; a field left empty keeps the preset's value."""
        model = self._model(self._provider())
        preset = PRICES.get(model)
        typed = [float(edit.text()) if edit.text().strip() else (getattr(preset, side) if preset else None)
                 for edit, side in ((self.input_price_edit, "input"), (self.output_price_edit, "output"))]
        if not model or None in typed:  # no model yet, or the other half of a new price is still to come
            return
        prices = {name: paid for name, paid in self._values["prices"].items() if name != model}
        if preset is None or tuple(typed) != (preset.input, preset.output):
            prices[model] = typed
        if prices != self._values["prices"]:
            self._set("prices", prices)

    def _reset_price(self) -> None:
        model = self._model(self._provider())
        self._set("prices", {name: paid for name, paid in self._values["prices"].items() if name != model})

    def _prices(self) -> dict:
        return prices_with(self._values["prices"])

    def _keep(self) -> None:
        if self.key_edit.text().strip():
            self._save_key(self.key_edit.text())

    def _save_key(self, key: str) -> None:
        try:
            self.keys.save(self._provider(), key)
        except Exception as error:  # Credential Manager can refuse; the key is never shown in the message
            self.test_result.say(t("The key could not be kept: {error}.", error=type(error).__name__))
        self.key_edit.clear()
        self._show()

    def _test(self) -> None:
        self.test_button.setEnabled(False)
        self.test_result.say(t("Testing..."))
        choice = (self._provider(), self._typed_model(self._provider()), self._values["region"], self._values["base_url"])
        threading.Thread(target=self._test_thread, args=choice, name="translation-test", daemon=True).start()

    def _test_thread(self, *choice) -> None:
        try:
            report, _ = self._run_test(*choice)
        except Exception as error:  # a network or SDK failure is a result to show, never a crash
            report = t("The test could not run: {kind}: {error}", kind=type(error).__name__, error=error)
        self._tested.emit(report)

    def _show_test(self, report: str) -> None:
        self.test_result.say(report)
        self.test_button.setEnabled(True)
        self.refresh_usage()  # the test's requests are counted

    # --- what is shown -----------------------------------------------------------------

    def reflect(self, section: str, key: str, value) -> None:
        if section == "translator":
            self._values[key] = value
            self._show()
        elif section == "sources":
            self._sources[key] = value
            self._show_costs()

    def set_running(self, running: bool) -> None:
        self._running = running
        self._started = self._choice()
        self._show()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_usage()

    def _choice(self) -> tuple:
        return self._provider(), self._typed_model(self._provider()), self._values["base_url"], self._values["region"]

    def _show(self) -> None:
        """Every control shows the settings as they are now, without saying anything back."""
        provider = self._provider()
        self.provider_box.blockSignals(True)
        self.provider_box.setCurrentIndex(max(0, self.provider_box.findData(provider)))
        self.provider_box.blockSignals(False)
        shown = {"model": provider != MICROSOFT, "base_url": provider == CUSTOM, "region": provider == MICROSOFT}
        for key, edit in (("model", self.model_edit), ("base_url", self.base_url_edit), ("region", self.region_edit)):
            edit.setText(self._typed_model(provider) if key == "model" else self._values[key])
            edit.setVisible(shown[key])
            self._labels[key].setVisible(shown[key])
        self.model_edit.setPlaceholderText(PRESETS[provider].model if provider in PRESETS else t("model name"))
        self.region_help.say(t("Region: only for a regional Microsoft resource; leave it empty for a Global one.")
                             if provider == MICROSOFT else "")
        self._show_price(provider)
        self.provider_note.say(t("This applies from the next session: the running session keeps its translator.")
                               if self._running and self._choice() != self._started else "")
        try:
            kept = self.keys.load(provider)
        except Exception as error:
            kept = ""
            self.test_result.say(t("Kept keys could not be read: {error}.", error=type(error).__name__))
        self.kept_key.setText(masked(kept) if kept else t("None kept"))
        self.forget_button.setEnabled(bool(kept))
        self.key_note.say(t("Keys are kept in Windows Credential Manager, never in a file. With no key kept, Claude "
                            "uses the Claude SDK's own sign-in.") if provider == CLAUDE
                          else t("Keys are kept in Windows Credential Manager, never in a file."))
        self._show_costs()
        self.refresh_usage()

    def _show_costs(self) -> None:
        self.cost_table.setText("\n".join(self._cost_line(name) for name in PROVIDERS))

    def _show_price(self, provider: str) -> None:
        ai, model = provider != MICROSOFT, self._model(provider)
        for widget in self._price_row:
            widget.setVisible(ai)
        price = self._prices().get(model) if model else None
        self.input_price_edit.setText(f"{price.input:g}" if price else "")
        self.output_price_edit.setText(f"{price.output:g}" if price else "")
        own = model in self._values["prices"]
        self.price_reset.setEnabled(own)
        if not ai or not model:
            note = ""
        elif own:
            note = t("Your own price for {model}, in US dollars per million tokens: input, then output.", model=model)
        elif price is not None:
            note = t("US dollars per million tokens for {model}, input then output: {source}.", model=model,
                     source=price.source)
        else:
            note = t("No price is known for {model}: enter it from the provider's pricing page, in US dollars per "
                     "million tokens (input, then output).", model=model)
        self.price_note.say(note)

    def _typed_model(self, provider: str) -> str:
        return self._values["models"].get(provider, "")

    def _model(self, provider: str) -> str:
        return self._typed_model(provider) or (PRESETS[provider].model if provider in PRESETS else "")

    def _cost_line(self, provider: str) -> str:
        label = provider_label(provider)
        if provider == MICROSOFT:
            return t("{provider}: free, up to {characters:,} characters a month", provider=label,
                     characters=FREE_CHARACTERS)
        model = self._model(provider)
        sources = sources_on(self._sources)
        cost = hourly_cost(model, sources, self._prices())
        if cost is None:
            return (t("{provider}: no price known for {model}", provider=label, model=model) if model
                    else t("{provider}: no price known", provider=label))
        return f"{label} ({model}): {per_hour(cost, sources)}"

    def refresh_usage(self) -> None:
        """This month's counts, read afresh: a session or a test may have added to them."""
        provider = self._provider()
        try:
            counts = self._usage().counts(provider)
        except Exception:  # an unreadable usage file must not keep settings from opening
            counts = {"characters": 0, "input_tokens": 0, "output_tokens": 0}
        if provider == MICROSOFT:
            used = counts["characters"]
            self.usage_line.setText(t("{used:,} of {free:,} free characters", used=used, free=FREE_CHARACTERS))
            near = used >= WARN_SHARE * FREE_CHARACTERS
            self.usage_warning.say([t("{share}% of this month's free characters are used; at the limit, translation "
                                      "pauses and the original lines continue.",
                                      share=round(used / FREE_CHARACTERS * 100))] if near else [])
            return
        tokens = {"input": counts["input_tokens"], "output": counts["output_tokens"]}
        price = self._prices().get(self._model(provider))
        if price is None:
            line = t("{input:,} input and {output:,} output tokens", **tokens)
        else:
            cost = (counts["input_tokens"] * price.input + counts["output_tokens"] * price.output) / 1_000_000
            line = t("{input:,} input and {output:,} output tokens, about ${cost:.2f}", cost=cost, **tokens)
        self.usage_line.setText(line)
        self.usage_warning.say([])
