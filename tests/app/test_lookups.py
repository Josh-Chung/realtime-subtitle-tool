"""Selection translation's flow (#7): from the hotkey to what the popup shows."""

import copy
import queue
import time
from datetime import date
from pathlib import Path

import pytest

from realtime_subtitles.app import lookups
from realtime_subtitles.app.lookups import (ASK_COPY, CANCEL, COPY_ALWAYS, COPY_NO, COPY_YES, COPYING, HIDE, NO_TRANSLATOR,
                                            NOT_TRANSLATED, NOTHING_SELECTED, PAUSED, PRIVATE, READING, SEND,
                                            TOO_LONG, TRANSLATE_ANYWAY, TRANSLATED, TRANSLATING, UNREADABLE,
                                            Lookups)
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.lookup import copying, selection
from realtime_subtitles.lookup.clipboard_history import DELETED, NOT_FOUND
from realtime_subtitles.lookup.copying import Copied
from realtime_subtitles.lookup.selection import Reading
from realtime_subtitles.output.lookups_file import LookupsFile
from realtime_subtitles.translation.provider import ProviderReply, Refused
from realtime_subtitles.translation.quota import Usage
from tests.translation.test_translator import StubProvider, log_lines  # noqa: F401 (a fixture)

CARD = "4111 1111 1111 1111"
WINDOW = 0x1234  # the program in front as the lookup began


@pytest.fixture
def make_lookups():
    """make(*selections, ...) -> (the flow, the queue of shown states, the provider, the provider_for calls)."""
    made = []

    def make(*selected, provider=None, problem="", usage=None, chinese=False, settings=None, keys=None,
             warm_for=lookups.WARM_SECONDS, warm_gap=lookups.WARM_GAP_SECONDS, copier=None, may_copy=True,
             clipboard=(True, False), remembered=None, save_lookup=None):
        shown, asked = queue.Queue(), []
        keys = keys if keys is not None else {}
        provider = provider or StubProvider()
        readings = [item if isinstance(item, Reading) else Reading(selection.READ, item, "Discord.exe")
                    for item in selected]
        flow = Lookups(settings or copy.deepcopy(load_defaults()), shown.put, usage or Usage(None),
                       interface_is_chinese=chinese, read=lambda: readings.pop(0),
                       provider_for=lambda translator: asked.append(dict(translator)) or
                       ((None, problem) if problem else (provider, "")),
                       key_of=lambda provider: keys.get(provider), run=lambda work: work(),
                       warm_for=warm_for, warm_gap=warm_gap,
                       copy_selection=copier or (lambda window: pytest.fail("nothing may be copied here")),
                       may_copy=lambda window: may_copy, clipboard_state=lambda: clipboard,
                       remember=lambda *choice: remembered.append(choice) if remembered is not None else None,
                       save_lookup=save_lookup or (lambda *lookup: None))
        made.append(flow)
        return flow, shown, provider, asked

    yield make
    for flow in made:
        flow.close()


def shown_until(shown: queue.Queue, *last: str, timeout: float = 3.0) -> list:
    """The states shown, up to the first whose kind is one of last."""
    states = []
    while not states or states[-1].kind not in last:
        states.append(shown.get(timeout=timeout))
    return states


def sent(provider) -> list[str]:
    return provider.texts()


def test_a_lookup_shows_at_once_then_translates_the_selection(make_lookups):
    flow, shown, provider, _ = make_lookups("look this up")

    flow.look_up()

    states = shown_until(shown, TRANSLATED)
    assert [s.kind for s in states] == [READING, TRANSLATING, TRANSLATED]
    assert (states[-1].text, states[-1].translation) == ("look this up", "<zh> look this up")
    request = provider.attempts[0][1]
    assert (request.text, request.source, request.target, request.lookup) == ("look this up", "en", "zh", True)


def test_nothing_selected_says_so_and_sends_nothing(make_lookups):
    flow, shown, provider, _ = make_lookups(Reading(selection.NOTHING_SELECTED, "", "Discord.exe"))

    flow.look_up()

    assert [s.kind for s in shown_until(shown, NOTHING_SELECTED)] == [READING, NOTHING_SELECTED]
    assert sent(provider) == []


@pytest.mark.parametrize("outcome", [selection.NO_TEXT_PATTERN, selection.FAILED, selection.TIMED_OUT])
def test_a_selection_that_could_not_be_read_says_so_and_sends_nothing(make_lookups, outcome):
    flow, shown, provider, _ = make_lookups(Reading(outcome, "", "Weixin.exe"), settings=copy_to_read("no"))

    flow.look_up(WINDOW)

    assert shown_until(shown, UNREADABLE)[-1].kind == UNREADABLE
    assert sent(provider) == []


def test_private_text_stops_and_asks_before_anything_is_sent(make_lookups):
    flow, shown, provider, _ = make_lookups(f"My card is {CARD}, thanks")

    flow.look_up()

    asking = shown_until(shown, PRIVATE)[-1]
    assert [asking.text[p.start:p.end] for p in asking.private] == [CARD]
    time.sleep(0.2)
    assert sent(provider) == []


def test_hide_them_and_send_the_rest_never_sends_the_private_part_and_puts_it_back(make_lookups):
    flow, shown, provider, _ = make_lookups(f"My card is {CARD}, thanks")
    flow.look_up()
    asking = shown_until(shown, PRIVATE)[-1]

    flow.choose(asking.number, HIDE)

    done = shown_until(shown, TRANSLATED)[-1]
    assert CARD not in sent(provider)[0] and "⟦1⟧" in sent(provider)[0]
    assert CARD in done.translation and done.lost == ()


def test_a_hidden_part_the_translation_lost_is_reported(make_lookups):
    flow, shown, provider, _ = make_lookups(f"My card is {CARD}", provider=StubProvider(
        lambda request, timeout, attempt: ProviderReply("我的卡号")))
    flow.look_up()
    flow.choose(shown_until(shown, PRIVATE)[-1].number, HIDE)

    assert shown_until(shown, TRANSLATED)[-1].lost == (CARD,)


def test_send_anyway_sends_the_text_as_it_is(make_lookups):
    flow, shown, provider, _ = make_lookups(f"My card is {CARD}")
    flow.look_up()

    flow.choose(shown_until(shown, PRIVATE)[-1].number, SEND)

    shown_until(shown, TRANSLATED)
    assert sent(provider) == [f"My card is {CARD}"]


def test_cancel_sends_nothing(make_lookups):
    flow, shown, provider, _ = make_lookups(f"My card is {CARD}")
    flow.look_up()

    flow.choose(shown_until(shown, PRIVATE)[-1].number, CANCEL)

    time.sleep(0.2)
    assert sent(provider) == [] and shown.empty()


def test_a_selection_over_the_limit_asks_first_with_no_cost_for_the_free_translator(make_lookups):
    long = "word " * (lookups.LIMIT // 5) + "x"
    flow, shown, provider, _ = make_lookups(long)
    flow.look_up()

    asking = shown_until(shown, TOO_LONG)[-1]
    assert len(asking.text) == lookups.LIMIT + 1 and (asking.paid, asking.cost) == (False, None)
    time.sleep(0.2)
    assert sent(provider) == []

    flow.choose(asking.number, TRANSLATE_ANYWAY)
    shown_until(shown, TRANSLATED)
    assert sent(provider) == [long]


def test_a_selection_at_the_limit_is_sent_without_asking(make_lookups):
    flow, shown, provider, _ = make_lookups("x" * lookups.LIMIT)
    flow.look_up()
    assert TOO_LONG not in [s.kind for s in shown_until(shown, TRANSLATED)]


def test_a_paid_translator_s_ask_carries_the_estimated_cost(make_lookups):
    settings = copy.deepcopy(load_defaults())
    settings["translator"]["provider"] = "claude"
    flow, shown, _, _ = make_lookups("x" * (lookups.LIMIT + 1), settings=settings)
    flow.look_up()

    asking = shown_until(shown, TOO_LONG)[-1]
    assert asking.paid and asking.cost is not None and asking.cost > 0


def test_while_translation_is_paused_a_lookup_says_so_and_sends_nothing(make_lookups):
    usage = Usage(None)
    usage.pause("stub")
    flow, shown, provider, _ = make_lookups("look this up", usage=usage)

    flow.look_up()

    assert shown_until(shown, PAUSED)[-1].text == "look this up"
    assert sent(provider) == []


def test_with_no_translator_the_lookup_says_why(make_lookups):
    flow, shown, _, _ = make_lookups("look this up", problem="No key for Microsoft Translator.")

    flow.look_up()

    assert shown_until(shown, NO_TRANSLATOR)[-1].message == "No key for Microsoft Translator."


def test_a_failed_translation_is_shown_as_not_translated(make_lookups):
    def refuse(request, timeout, attempt):
        raise Refused("empty reply")

    flow, shown, _, _ = make_lookups("look this up", provider=StubProvider(refuse))
    flow.look_up()

    assert shown_until(shown, NOT_TRANSLATED)[-1].text == "look this up"


def test_a_new_lookup_drops_the_late_answer_of_the_one_before(make_lookups):
    def slow_first(request, timeout, attempt):
        if request.text == "first":
            time.sleep(0.3)
        return ProviderReply(f"<{request.text}>")

    flow, shown, _, _ = make_lookups("first", "second", provider=StubProvider(slow_first))
    flow.look_up()
    flow.look_up()

    states = shown_until(shown, TRANSLATED)
    time.sleep(0.5)
    while not shown.empty():
        states.append(shown.get())
    assert [s.translation for s in states if s.kind == TRANSLATED] == ["<second>"]


def test_a_choice_for_an_older_lookup_never_answers_the_newer_one_s_question(make_lookups):
    flow, shown, provider, _ = make_lookups(f"card {CARD}", f"another card {CARD}")
    flow.look_up()
    old = shown_until(shown, PRIVATE)[-1]
    flow.look_up()
    new = shown_until(shown, PRIVATE)[-1]

    flow.choose(old.number, SEND)

    time.sleep(0.2)
    assert sent(provider) == []
    flow.choose(new.number, HIDE)
    shown_until(shown, TRANSLATED)
    assert CARD not in sent(provider)[0]


@pytest.mark.parametrize("chinese, target", [(True, "zh"), (False, "en")])
def test_a_tie_is_translated_into_the_interface_s_language(make_lookups, chinese, target):
    flow, shown, provider, _ = make_lookups("OK 好", chinese=chinese)
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert provider.attempts[0][1].target == target


def test_the_translator_is_built_once_and_again_when_its_settings_change(make_lookups):
    settings = copy.deepcopy(load_defaults())
    flow, shown, _, asked = make_lookups("one", "two", "three", settings=settings)
    for _ in range(2):
        flow.look_up()
        shown_until(shown, TRANSLATED)
    assert len(asked) == 1

    settings["translator"]["provider"] = "claude"
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert [a["provider"] for a in asked] == ["microsoft", "claude"]


def test_a_key_changed_in_settings_reaches_the_next_lookup(make_lookups):
    """Keys live in Credential Manager, not in the settings, so the flow checks the key itself."""
    keys = {"microsoft": "first-key"}
    flow, shown, _, asked = make_lookups("one", "two", "three", keys=keys)
    flow.look_up()
    shown_until(shown, TRANSLATED)
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert len(asked) == 1

    keys["microsoft"] = "second-key"
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert len(asked) == 2


def test_a_lookup_counts_into_the_app_s_usage(make_lookups):
    usage = Usage(None)
    flow, shown, _, _ = make_lookups("look this up", usage=usage, provider=StubProvider(
        lambda request, timeout, attempt: ProviderReply("查一下", characters=len(request.text))))
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert usage.counts("stub")["characters"] == len("look this up")


def test_each_lookup_step_is_logged_with_its_time_and_never_its_text(make_lookups, log_lines):
    flow, shown, _, _ = make_lookups("look this up", Reading(selection.NO_TEXT_PATTERN, "", "Weixin.exe"))
    flow.look_up()
    shown_until(shown, TRANSLATED)
    flow.look_up()
    shown_until(shown, UNREADABLE)

    lines = log_lines()
    assert not any("look this up" in line or "查" in line for line in lines)
    read = [line for line in lines if "lookup_read" in line]
    assert 'outcome="read"' in read[0] and 'program="Discord.exe"' in read[0] and "ms=" in read[0]
    assert 'outcome="no text pattern"' in read[1] and 'program="Weixin.exe"' in read[1]
    assert any("lookup_translator_built" in line and 'provider="stub"' in line and "ms=" in line for line in lines)
    assert any("lookup_answered" in line and 'outcome="translated"' in line and "ms=" in line for line in lines)


class WarmProvider(StubProvider):
    """A provider that can keep its connection open; its first warm-up fails, as on a connection just closed."""

    def __init__(self):
        super().__init__()
        self.warmed = []

    def warm(self, timeout):
        self.warmed.append(time.monotonic())
        if len(self.warmed) == 1:
            raise RuntimeError("the client has been closed")
        return True


def test_the_connection_is_kept_warm_for_a_while_after_a_lookup_and_no_longer(make_lookups):
    """Josh's choice B (2026-12-19): warm-ups go out only for a while after a lookup, so an idle app sends nothing,
    and a reading session's lookups after the first find the connection open."""
    provider = WarmProvider()
    flow, shown, _, _ = make_lookups("one", provider=provider, warm_for=0.3, warm_gap=0.05)
    time.sleep(0.2)
    assert provider.warmed == []  # no lookup yet: nothing goes out

    flow.look_up()
    shown_until(shown, TRANSLATED)
    time.sleep(0.6)
    count = len(provider.warmed)
    assert 3 <= count <= 8  # about one every 0.05 s for 0.3 s; the first one's failure stopped none after it
    time.sleep(0.3)
    assert len(provider.warmed) == count  # the while has passed


def test_the_log_tells_whether_a_lookup_found_the_connection_open(make_lookups, log_lines):
    """Each lookup and each warm-up is logged with the connections opened so far: the same number again means the
    connection held, one more means a new one had to be opened. Never the text (B1)."""
    provider = WarmProvider()
    provider.connections = 1
    flow, shown, _, _ = make_lookups("look this up", provider=provider, warm_for=0.3, warm_gap=0.05)
    flow.look_up()
    shown_until(shown, TRANSLATED)
    time.sleep(0.25)
    flow.close()
    lines = log_lines()
    answered = [line for line in lines if "lookup_answered" in line]
    warmed = [line for line in lines if "lookup_warmed" in line]
    assert len(answered) == 1 and "connections=1" in answered[0]
    assert len(warmed) >= 2 and all('provider="stub"' in line and "ms=" in line and "connections=1" in line for line in warmed)
    assert 'outcome="failed"' in warmed[0] and 'outcome="answered"' in warmed[1]  # the first one raises
    assert not any("look this up" in line for line in lines)


def test_a_provider_that_counts_no_connections_is_logged_without_them(make_lookups, log_lines):
    flow, shown, _, _ = make_lookups("look this up")
    flow.look_up()
    shown_until(shown, TRANSLATED)
    assert [line for line in log_lines() if "lookup_answered" in line and "connections" not in line]


def test_closing_the_flow_stops_its_warm_ups(make_lookups):
    provider = WarmProvider()
    flow, shown, _, _ = make_lookups("one", provider=provider, warm_for=10.0, warm_gap=0.05)
    flow.look_up()
    shown_until(shown, TRANSLATED)
    time.sleep(0.2)
    flow.close()
    time.sleep(0.1)  # a warm-up under way ends
    count = len(provider.warmed)
    time.sleep(0.3)
    assert count >= 2 and len(provider.warmed) == count


# --- reading by copying (F1) ---------------------------------------------------------------------------------

UNREADABLE_READING = Reading(selection.NO_TEXT_PATTERN, "", "Weixin.exe")


def copy_to_read(choice: str, tell_pushed_out: bool = True) -> dict:
    settings = copy.deepcopy(load_defaults())
    settings["lookups"].update(copy_to_read=choice, tell_pushed_out=tell_pushed_out)
    return settings


class Copier:
    """Reading by copying: hands out copied, one per call, and notes each window it was asked to copy from."""

    def __init__(self, *copied):
        self.copied, self.windows = list(copied), []

    def __call__(self, window):
        self.windows.append(window)
        return self.copied.pop(0)


def test_copying_is_offered_and_nothing_is_copied_until_the_user_answers(make_lookups):
    copier = Copier()
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, clipboard=(True, False))

    flow.look_up(WINDOW)

    offer = shown_until(shown, ASK_COPY)[-1]
    assert (offer.history_on, offer.cloud_sync_on) == (True, False)  # the offer's words follow Windows' settings
    time.sleep(0.2)
    assert copier.windows == [] and sent(provider) == []


def test_read_it_by_copying_copies_this_once_and_the_next_lookup_asks_again(make_lookups):
    """Ask first asks every time (Josh, 2026-12-19, after his first try)."""
    copier, remembered = Copier(Copied(copying.COPIED, "copied text", DELETED)), []
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, UNREADABLE_READING, copier=copier,
                                            remembered=remembered)
    flow.look_up(WINDOW)
    offer = shown_until(shown, ASK_COPY)[-1]

    flow.choose(offer.number, COPY_YES)

    states = shown_until(shown, TRANSLATED)
    assert [s.kind for s in states] == [COPYING, TRANSLATING, TRANSLATED]
    assert states[-1].text == "copied text" and sent(provider) == ["copied text"]
    assert copier.windows == [WINDOW] and remembered == []
    flow.look_up(WINDOW)
    assert shown_until(shown, ASK_COPY)[-1].kind == ASK_COPY


def test_always_read_it_by_copying_turns_asking_off_and_copies(make_lookups):
    copier, remembered = Copier(Copied(copying.COPIED, "copied text", DELETED)), []
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, remembered=remembered)
    flow.look_up(WINDOW)

    flow.choose(shown_until(shown, ASK_COPY)[-1].number, COPY_ALWAYS)

    assert [s.kind for s in shown_until(shown, TRANSLATED)] == [COPYING, TRANSLATING, TRANSLATED]
    assert copier.windows == [WINDOW] and remembered == [("lookups", "copy_to_read", "yes")]


def test_don_t_copy_copies_nothing_and_changes_no_setting(make_lookups):
    remembered = []
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, remembered=remembered)
    flow.look_up(WINDOW)

    flow.choose(shown_until(shown, ASK_COPY)[-1].number, COPY_NO)

    assert shown_until(shown, UNREADABLE)[-1].kind == UNREADABLE
    assert remembered == [] and sent(provider) == []


def test_an_offer_closed_unanswered_remembers_nothing_and_copies_nothing(make_lookups):
    remembered = []
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, remembered=remembered)
    flow.look_up(WINDOW)

    flow.choose(shown_until(shown, ASK_COPY)[-1].number, CANCEL)

    time.sleep(0.2)
    assert remembered == [] and shown.empty()


def test_with_copying_allowed_an_unreadable_selection_is_copied_without_asking(make_lookups):
    copier = Copier(Copied(copying.COPIED, "copied text", DELETED))
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, settings=copy_to_read("yes"))

    flow.look_up(WINDOW)

    assert [s.kind for s in shown_until(shown, TRANSLATED)] == [READING, TRANSLATING, TRANSLATED]
    assert copier.windows == [WINDOW]


def test_a_program_that_must_never_copy_is_never_offered_copying(make_lookups):
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, may_copy=False)
    flow.look_up(WINDOW)
    assert [s.kind for s in shown_until(shown, UNREADABLE)] == [READING, UNREADABLE]


def test_copied_text_goes_through_the_privacy_check_like_any_selection(make_lookups):
    copier = Copier(Copied(copying.COPIED, f"card {CARD}", DELETED))
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, settings=copy_to_read("yes"))
    flow.look_up(WINDOW)
    shown_until(shown, PRIVATE)
    time.sleep(0.2)
    assert sent(provider) == []


@pytest.mark.parametrize("tell, told", [(True, True), (False, False)])
def test_a_copy_that_pushed_out_an_entry_is_told_on_each_state_of_its_lookup_unless_turned_off(make_lookups, tell,
                                                                                               told):
    copier = Copier(Copied(copying.COPIED, "copied text", DELETED, pushed_out=True))
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, "read through UI Automation", copier=copier,
                                            settings=copy_to_read("yes", tell_pushed_out=tell))
    flow.look_up(WINDOW)
    states = shown_until(shown, TRANSLATED)[1:]  # after READING

    assert [s.copy.pushed_out for s in states] == [told, told]
    flow.look_up(WINDOW)
    assert all(s.copy is None for s in shown_until(shown, TRANSLATED))  # the next lookup did not copy


def test_a_copy_that_could_not_be_read_says_so_with_what_became_of_the_clipboard(make_lookups):
    copier = Copier(Copied(copying.NOT_TEXT, history=NOT_FOUND, put_back=False))
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, settings=copy_to_read("yes"))
    flow.look_up(WINDOW)

    unreadable = shown_until(shown, UNREADABLE)[-1]
    assert (unreadable.copy.history, unreadable.copy.put_back) == (NOT_FOUND, False)


def test_a_copy_is_logged_with_its_outcome_and_never_its_text(make_lookups, log_lines):
    copier = Copier(Copied(copying.COPIED, "copied text", DELETED, pushed_out=True))
    flow, shown, provider, _ = make_lookups(UNREADABLE_READING, copier=copier, settings=copy_to_read("yes"))
    flow.look_up(WINDOW)
    shown_until(shown, TRANSLATED)

    lines = log_lines()
    copied = [line for line in lines if "lookup_copied" in line]
    assert len(copied) == 1 and 'outcome="copied"' in copied[0] and 'history="deleted"' in copied[0]
    assert "pushed_out=1" in copied[0] and "ms=" in copied[0]
    assert not any("copied text" in line for line in lines)


# --- the lookups file (F6) ---

def saving(on: bool, folder: str = r"C:\Saves") -> dict:
    settings = copy.deepcopy(load_defaults())
    settings["lookups"]["save"] = on
    settings["save_folder"]["path"] = folder
    return settings


def test_a_translated_lookup_is_saved_in_the_save_folder_while_save_lookups_is_on(make_lookups):
    saved = queue.Queue()
    flow, _, _, _ = make_lookups("look this up", settings=saving(True), save_lookup=lambda *lookup: saved.put(lookup))

    flow.look_up()

    assert saved.get(timeout=3) == (Path(r"C:\Saves"), "look this up", "<zh> look this up", ())


def test_nothing_is_saved_while_save_lookups_is_off_as_it_is_by_default(make_lookups):
    saved = queue.Queue()
    flow, shown, _, _ = make_lookups("look this up", save_lookup=lambda *lookup: saved.put(lookup))

    flow.look_up()

    shown_until(shown, TRANSLATED)
    time.sleep(0.2)
    assert load_defaults()["lookups"]["save"] is False and saved.empty()


@pytest.mark.parametrize("choice, hidden", [(HIDE, (CARD,)), (SEND, ())])
def test_the_file_is_told_which_private_parts_were_hidden_from_the_translator(make_lookups, choice, hidden):
    saved = queue.Queue()
    flow, shown, _, _ = make_lookups(f"My card is {CARD}", settings=saving(True),
                                     save_lookup=lambda *lookup: saved.put(lookup))
    flow.look_up()

    flow.choose(shown_until(shown, PRIVATE)[-1].number, choice)

    _, text, translation, told = saved.get(timeout=3)
    assert told == hidden and CARD in text and CARD in translation  # the file hides what it is told


def test_a_lookup_not_translated_is_not_saved(make_lookups):
    def refuse(request, timeout, attempt):
        raise Refused("empty reply")

    saved = queue.Queue()
    flow, shown, _, _ = make_lookups("look this up", provider=StubProvider(refuse), settings=saving(True),
                                     save_lookup=lambda *lookup: saved.put(lookup))
    flow.look_up()

    shown_until(shown, NOT_TRANSLATED)
    time.sleep(0.2)
    assert saved.empty()


def test_a_lookup_a_newer_one_replaced_is_not_saved(make_lookups):
    def slow_first(request, timeout, attempt):
        if request.text == "first":
            time.sleep(0.3)
        return ProviderReply(f"<{request.text}>")

    saved = queue.Queue()
    flow, _, _, _ = make_lookups("first", "second", provider=StubProvider(slow_first), settings=saving(True),
                                 save_lookup=lambda *lookup: saved.put(lookup))
    flow.look_up()
    flow.look_up()

    assert saved.get(timeout=3)[1] == "second"
    time.sleep(0.5)
    assert saved.empty()


@pytest.mark.parametrize("on", [True, False])
def test_with_save_lookups_on_the_day_s_file_holds_the_lookup_and_with_it_off_nothing_is_on_the_disk(
        make_lookups, tmp_path, on):
    folder, done = tmp_path / "saves", queue.Queue()
    folder.mkdir()
    lookups_file = LookupsFile(tmp_path / "default")
    flow, shown, _, _ = make_lookups("look this up", settings=saving(on, str(folder)),
                                     save_lookup=lambda *lookup: (lookups_file.add(*lookup), done.put(True)))
    flow.look_up()

    shown_until(shown, TRANSLATED)
    if on:
        done.get(timeout=3)
    time.sleep(0.2)
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    if on:
        assert files == [folder / f"lookups_{date.today():%Y-%m-%d}.txt"]
        assert files[0].read_text(encoding="utf-8").endswith("\nlook this up\n<zh> look this up\n\n")
    else:
        assert files == []
