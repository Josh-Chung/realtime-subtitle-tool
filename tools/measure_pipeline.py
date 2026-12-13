"""Times the live pipeline on this PC against the performance targets (phase-2-execution.md Step 3).

The public test slice plays through a real session -- the stream workers,
the engines, the line cutting and cleanup, the echo guard and the
coordinator, at the Settings Contract's defaults -- from two stand-in
devices that hand out the recording in 10 ms packets, as fast as a device
would capture it, in a common device format (48 kHz, two channels), so the
app's own conversion is part of the load. PC audio plays the slice from
its start, the microphone from halfway through, so the echo guard hears two
different talks. No device is opened and nothing is played or recorded.
Translation is off unless --translate is given: then the Settings
Contract's provider translates each final with its kept key, as the app
does, and the characters count toward the month's usage; only final text
is sent, as in the app (B1).

What it reads from the UI queue, as the window reads it, timed as Step 3
says (tools/spoken_times.py reads the model's own word times):
- a partial delay for each word, once, when it first shows -- in a partial
  or a line -- minus when it was spoken: its latest timestamp from the
  model. A Chinese character and an English word or number are one word;
- a final delay: when a line shows, minus when its last word was spoken --
  for a piece cut from an engine line's final, the engine line's last word;
  its target is the line-closing silence plus 1.0 s;
- a translation delay: when a line's translation shows, minus when the line
  itself showed; a line given up untranslated counts against the target.
The first two add the window's whole 40 ms timer, the worst case for the
screen; a translation and its line wait on the same timer, so it cancels.
Each line is tagged by its last mark -- a sentence end, a comma (a long
sentence cut), or none (closed by a pause or the 20 s limit, mid-thought)
-- and the tag is kept, never the text. After the run, one pass of the
slice through a fresh engine, unpaced, is scored as the PC test scores it.

--line-closing-silence sets the silence after speech that closes a line
(sherpa-onnx's rule 2) for this run only; without it, the run uses the
Settings Contract's, as the app does (row 19). The value in force is read
back from the loaded model.
The session's clock starts a few milliseconds before this tool's, so each
delay reads that much low.

How it judges, against the Step 3 table: a delay target passes when at
least 90% of its delays are within it (the table names no percentile; the
median, the 90th percentile and the worst are reported too). Endurance
needs an hour with both streams, no falling-behind or stopped notice, and
a 90th-percentile partial delay in the last ten minutes no more than
0.25 s above the first ten -- a backlog that grows shows as a delay that
grows. Load is the process's CPU time over the run as a share of all cores
(Task Manager's way) and its peak working set; this tool's own feeding and
its copy of the slice count too, so both read a little high.

Only numbers are kept, printed and saved, never what was said (B1).

Run from the repository root, with the app closed and the PC plugged in:
    .venv/Scripts/python tools/measure_pipeline.py --minutes 60
"""

import argparse
import json
import os
import queue
import sys
import time
from dataclasses import asdict, dataclass
from functools import partial

import numpy as np

from realtime_subtitles.app.live import echo_guard_from
from realtime_subtitles.app.test_my_pc_command import cpu_name
from realtime_subtitles.app.translate import chosen_provider, usage_file
from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.pctest.runner import TestItem, run_candidate
from realtime_subtitles.pctest.speed import cpu_percent, peak_memory_bytes
from realtime_subtitles.pctest.test_set import SLICE_WAV, read_wav_16k, slice_dir, slice_reference
from realtime_subtitles.pipeline.coordinator import PENDING, TRANSLATED, Line
from realtime_subtitles.pipeline.sentence_lines import COMMAS, ENDS
from realtime_subtitles.pipeline.session import Session, StreamPlan
from realtime_subtitles.pipeline.stream_worker import FALLING_BEHIND, STOPPED, StreamNotice
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.recognition.sherpa_engine import EngineMaker
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import TranslationNotice, Translator
from realtime_subtitles.ui.qt_bridge import UI_PUMP_MS
from spoken_times import SpokenTimes, TimedEngine, TokenTap

PLAYED_RATE = 48_000  # a common device format: the app converts it to 16 kHz, as it would a real device's
CHANNELS = 2
PACKET_SECONDS = 0.01  # a device hands out audio in packets about this long
SCREEN_SECONDS = UI_PUMP_MS / 1000  # the window takes from the UI queue this often: the worst case is added

# The Step 3 table (phase-2-execution.md, restated 2026-12-13)
PARTIAL_TARGET = 1.0  # s: each word on screen after it is spoken
FINAL_AFTER_SILENCE = 1.0  # s: the final line on screen within the line-closing silence plus this, after its last word
TRANSLATION_TARGET = 1.5  # s: the translation line after its final line shows (free provider, normal network)
ENDURANCE_MINUTES = 60  # both streams, with no growing backlog
CPU_TARGET = 50.0  # % of all cores, on average
MEMORY_TARGET_MB = 1.5 * 1024  # 1.5 GB

# How a line ends: its last mark, as the app's line cutting reads marks (English . , ; : end a text too)
SENTENCE_END, COMMA, NO_MARK = "sentence end", "comma", "no mark"

# How this tool judges them (its docstring says why)
SHARE_REQUIRED = 0.9
WINDOW_SECONDS = 600.0
GROWTH_ALLOWED = 0.25
PROGRESS_SECONDS = 300.0


class LoopedRecording:
    """A 16 kHz recording played at PLAYED_RATE from a start point, looping for as long as it is asked."""

    def __init__(self, samples: np.ndarray, start_seconds: float = 0.0):
        self._samples = np.asarray(samples, dtype=np.float32)
        self._start = round(start_seconds * RECOGNIZER_RATE)
        self._hold = PLAYED_RATE // RECOGNIZER_RATE  # each 16 kHz sample held for this many frames

    def frames(self, first: int, count: int) -> np.ndarray:
        """Mono frames first to first + count."""
        index = (np.arange(first, first + count) // self._hold + self._start) % self._samples.size
        return self._samples[index]


def recording_device(source: str) -> AudioDevice:
    """The stand-in device a source plays from."""
    kind = LOOPBACK if source == PC_AUDIO else INPUT
    return AudioDevice(f"Test slice as {source}", kind, CHANNELS, PLAYED_RATE, True, -1)


class RecordingStream:
    """Stands in for an open device: whole packets of the recording, once a device would have captured them."""

    def __init__(self, device: AudioDevice, recording: LoopedRecording, clock=time.monotonic):
        self.device, self._recording, self._clock = device, recording, clock
        self._opened = clock()
        self._given = 0  # frames handed out so far
        self._packet = round(PACKET_SECONDS * PLAYED_RATE)

    def read_ready(self) -> np.ndarray:
        """The interleaved frames of every packet completed since the last read; empty when none is."""
        due = int((self._clock() - self._opened) / PACKET_SECONDS) * self._packet
        if due <= self._given:
            return np.zeros(0, dtype=np.float32)
        mono = self._recording.frames(self._given, due - self._given)
        self._given = due
        return np.repeat(mono, CHANNELS)

    def close(self) -> None:
        pass


@dataclass(frozen=True)
class Delay:
    """One timed moment; never what was said (B1)."""

    source: str
    arrived: float  # seconds into the run
    seconds: float  # from the word spoken, or a translation's line shown, to the screen
    ending: str = ""  # a line's: SENTENCE_END, COMMA or NO_MARK


def ending_of(text: str) -> str:
    """How a line ends, by its last mark."""
    last = text.rstrip()[-1:]
    if last and last in ENDS + ".":
        return SENTENCE_END
    if last and last in COMMAS + ",;:":
        return COMMA
    return NO_MARK


def final_target(line_closing_silence: float) -> float:
    """The final-line target: waiting for the pause is a setting, so only the delay after it counts (Step 3)."""
    return line_closing_silence + FINAL_AFTER_SILENCE


class Timer:
    """Reads the UI queue as the window does, and times each new word and each line."""

    def __init__(self, spoken: SpokenTimes | None = None):
        self.spoken = spoken or SpokenTimes()  # when each word and each line was spoken (TimedEngine notes them)
        self.partials: list[Delay] = []
        self.finals: list[Delay] = []
        self.translations: list[Delay] = []
        self.sent = 0  # lines handed to the translator
        self.not_translated = 0  # of those, given up untranslated (TR8)
        self.notices: list[tuple[float, str, str]] = []  # (seconds into the run, source, kind)
        self.translation_notices: list[tuple[float, str]] = []  # (seconds into the run, kind)
        self._pending: set[int] = set()  # line numbers waiting for their translation
        self._shown: dict[int, float] = {}  # line number: when it showed

    def take(self, item, now: float) -> None:
        """One item from the UI queue, which arrived now (seconds into the run)."""
        if isinstance(item, StreamNotice):
            self.notices.append((now, item.source, item.kind))
        elif isinstance(item, TranslationNotice):
            self.translation_notices.append((now, item.kind))
        elif isinstance(item, Line):
            final = item.final
            if item.number not in self._shown:  # a line comes again when its translation arrives
                self._shown[item.number] = now
                self._words(final.source, final.end, now)  # words no partial showed first
                spoken = self.spoken.line_spoken(final.source, final.end)
                self.finals.append(Delay(final.source, now, now - spoken + SCREEN_SECONDS, ending_of(final.text)))
            if item.status == PENDING:
                if item.number not in self._pending:
                    self._pending.add(item.number)
                    self.sent += 1
            elif item.number in self._pending:  # its translation, or its giving up
                self._pending.discard(item.number)
                if item.status == TRANSLATED:
                    self.translations.append(
                        Delay(final.source, now, now - self._shown[item.number], ending_of(final.text)))
                else:
                    self.not_translated += 1
        elif isinstance(item, RecognitionEvent) and item.kind == PARTIAL:
            self._words(item.source, item.end, now)

    def _words(self, source: str, end: float, now: float) -> None:
        """Times each word that an event ending at end shows for the first time."""
        for spoken in self.spoken.shown(source, end):
            self.partials.append(Delay(source, now, now - spoken + SCREEN_SECONDS))


def summary(delays: list[Delay], target: float) -> dict:
    """The median, the 90th percentile, the worst, and the share within the target."""
    values = np.array([d.seconds for d in delays])
    if not values.size:
        return {"count": 0, "median": None, "p90": None, "worst": None, "within": 0.0}
    return {"count": int(values.size), "median": float(np.median(values)), "p90": float(np.percentile(values, 90)),
            "worst": float(values.max()), "within": float(np.mean(values <= target))}


def by_ending(delays: list[Delay], target: float) -> dict[str, dict]:
    """The summary of the lines of each ending."""
    return {ending: summary([d for d in delays if d.ending == ending], target)
            for ending in (SENTENCE_END, COMMA, NO_MARK) if any(d.ending == ending for d in delays)}


def windows(delays: list[Delay], seconds: float = WINDOW_SECONDS) -> list[dict]:
    """The delays in windows by when they arrived, each with its count, median and 90th percentile."""
    groups: dict[int, list[float]] = {}
    for d in delays:
        groups.setdefault(int(d.arrived // seconds), []).append(d.seconds)
    return [{"from_minute": int(index * seconds / 60), "count": len(values), "median": float(np.median(values)),
             "p90": float(np.percentile(values, 90))} for index, values in sorted(groups.items())]


@dataclass(frozen=True)
class Verdict:
    name: str
    passed: bool | None  # None: not run, so never a PASS
    detail: str


def _delay_verdict(name: str, delays: list[Delay], target: float, what: str) -> Verdict:
    s = summary(delays, target)
    if not s["count"]:
        return Verdict(name, False, f"{what}: nothing was timed")
    return Verdict(name, s["within"] >= SHARE_REQUIRED,
                   f"{what}: {s['within']:.0%} within {target:g} s (needs {SHARE_REQUIRED:.0%}); median "
                   f"{s['median']:.2f} s, 90th percentile {s['p90']:.2f} s, worst {s['worst']:.2f} s; {s['count']} timed")


def _translation(timer: Timer) -> Verdict:
    what = "translation line on screen after its final line"
    if not timer.sent:
        return Verdict("translation", None, f"{what}: translation was off")
    resolved = len(timer.translations) + timer.not_translated
    if not timer.translations:
        return Verdict("translation", False, f"{what}: none of {resolved} lines was translated")
    s = summary(timer.translations, TRANSLATION_TARGET)
    within = s["within"] * s["count"] / resolved  # a line given up untranslated is never within
    return Verdict("translation", within >= SHARE_REQUIRED,
                   f"{what}: {within:.0%} within {TRANSLATION_TARGET:g} s (needs {SHARE_REQUIRED:.0%}); median "
                   f"{s['median']:.2f} s, 90th percentile {s['p90']:.2f} s, worst {s['worst']:.2f} s; "
                   f"{s['count']} translated, {timer.not_translated} not translated")


def _endurance(timer: Timer, minutes: float) -> Verdict:
    if minutes < ENDURANCE_MINUTES:
        return Verdict("endurance", None, f"the run lasted {minutes:.1f} minutes; the target asks for "
                                          f"{ENDURANCE_MINUTES} with both streams")
    trouble = [kind for _, _, kind in timer.notices if kind in (FALLING_BEHIND, STOPPED)]
    found = windows(timer.partials)
    growth = found[-1]["p90"] - found[0]["p90"] if len(found) > 1 else 0.0
    return Verdict("endurance", not trouble and growth <= GROWTH_ALLOWED,
                   f"{minutes:.0f} minutes, both streams: {len(trouble)} falling-behind or stopped notices; the partial "
                   f"delay's 90th percentile moved {growth:+.2f} s from the first ten minutes to the last "
                   f"(allowed +{GROWTH_ALLOWED:.2f} s)")


def verdicts(timer: Timer, cpu: float, memory_mb: float, minutes: float, line_closing_silence: float) -> list[Verdict]:
    """Each Step 3 target this tool can measure, judged."""
    return [
        _delay_verdict("partial", timer.partials, PARTIAL_TARGET, "each word on screen after it is spoken"),
        _delay_verdict("final", timer.finals, final_target(line_closing_silence),
                       "final line on screen after its last word"),
        _translation(timer),
        _endurance(timer, minutes),
        Verdict("cpu", cpu <= CPU_TARGET, f"average CPU {cpu:.1f}% of all cores (target at most {CPU_TARGET:g}%)"),
        Verdict("memory", memory_mb <= MEMORY_TARGET_MB,
                f"peak memory {memory_mb:.0f} MB (target at most {MEMORY_TARGET_MB:.0f} MB)"),
    ]


def report_text(found: list[Verdict]) -> str:
    """One line per target: PASS, FAIL or NOT RUN, then its numbers."""
    marks = {True: "PASS   ", False: "FAIL   ", None: "NOT RUN"}
    return "\n".join(f"{marks[v.passed]} {v.name}: {v.detail}" for v in found)


@dataclass
class Result:
    timer: Timer
    seconds: float  # how long the session ran
    cpu_percent: float
    memory_mb: float
    echoes_dropped: int


def measure(seconds: float, settings: dict, make_engine, samples: np.ndarray, out=print,
            clock=time.monotonic, provider=None, usage: Usage | None = None,
            spoken: SpokenTimes | None = None) -> Result:
    """Play the recording through a session for seconds, both sources; make_engine(source) gives each its engine.

    spoken is where the engines note when each word and line was spoken (TimedEngine). With a provider, a
    translator translates each final, as the app's live session does, counting usage."""
    recordings = {PC_AUDIO: LoopedRecording(samples),
                  MICROPHONE: LoopedRecording(samples, samples.size / RECOGNIZER_RATE / 2)}

    def opener(source: str):
        return lambda: RecordingStream(recording_device(source), recordings[source], clock)

    plans = [StreamPlan(PC_AUDIO, opener(PC_AUDIO), partial(make_engine, PC_AUDIO)),
             StreamPlan(MICROPHONE, opener(MICROPHONE), partial(make_engine, MICROPHONE),
                        settings["microphone"]["input_channel"])]
    ui: queue.Queue = queue.Queue()
    translator = None
    if provider is not None:
        translator = Translator(provider, tuple(settings["language"]["pair"]), usage=usage, notify=ui.put)
    session = Session(plans, ui, dict, translate=translator and translator.translate,
                      echo_guard=echo_guard_from(settings),
                      clean_up=settings["cleanup"]["repeats_and_fillers"],
                      mute_microphone=settings["echo_guard"]["mute_microphone_while_pc_plays"],
                      one_sentence=settings["lines"]["one_sentence_per_line"])
    timer = Timer(spoken)
    target = final_target(settings["recognition"]["line_closing_silence"])
    if translator is not None:
        translator.start()
    session.start()
    started, cpu_started = clock(), time.process_time()
    progress_at = PROGRESS_SECONDS
    try:
        while (now := clock() - started) < seconds:
            try:
                timer.take(ui.get(timeout=0.2), clock() - started)
            except queue.Empty:
                pass
            if now >= progress_at:
                progress_at += PROGRESS_SECONDS
                partials, finals = summary(timer.partials, PARTIAL_TARGET), summary(timer.finals, target)
                out(f"  {now / 60:.0f} of {seconds / 60:.0f} min: {partials['count']} words timed, 90th percentile "
                    f"{partials['p90'] or 0:.2f} s; {finals['count']} lines, 90th percentile {finals['p90'] or 0:.2f} s")
    finally:
        try:
            session.stop()  # the lines Stop closes are not timed: their moment is Stop's, not a pause's
        finally:
            if translator is not None:
                translator.stop()
    wall = clock() - started
    return Result(timer, wall, cpu_percent(time.process_time() - cpu_started, wall, os.cpu_count() or 1),
                  peak_memory_bytes() / 2**20, session.echoes_dropped)


def slice_error_rate(make_engine, samples: np.ndarray, reference: str) -> float:
    """One pass of the slice through a fresh engine, unpaced, scored as the PC test scores it."""
    item = TestItem("slice", samples, reference)
    result = run_candidate({PC_AUDIO: make_engine(PC_AUDIO)}, {PC_AUDIO: [item]}, 0.0, CHUNK_SECONDS, paced=False)
    return result.scores[item.name].rate


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Time the live pipeline against the Step 3 performance targets.")
    parser.add_argument("--minutes", type=float, default=ENDURANCE_MINUTES, help="how long to run (default 60)")
    parser.add_argument("--line-closing-silence", type=float, metavar="SECONDS",
                        help="the silence after speech that closes a line, for this run (default: the app's)")
    parser.add_argument("--translate", action="store_true",
                        help="translate with the Settings Contract's provider and its kept key (counts toward usage)")
    args = parser.parse_args(argv)
    settings = load_defaults()
    spec = models.load_model_spec()
    if problems := models.check_files(spec, models.model_dir(spec)):
        print(f"The speech model is not usable: {'; '.join(problems)}")
        return 1
    wav = slice_dir() / SLICE_WAV
    if not wav.exists():
        print("The public test slice is not in the data folder: run Test my PC once, which downloads it.")
        return 1
    provider = usage = None
    if args.translate:
        provider, problem = chosen_provider(settings["translator"]["provider"])
        if provider is None:
            print(problem)
            return 1
        usage = Usage(usage_file())
        billed_before = usage.counts(provider.name)["characters"]
        print(f"Translating with {provider.label}, its key read from Windows Credential Manager.", flush=True)
    threads = settings["recognition"]["threads"]
    print(f"Loading {spec.name} with {threads} threads ...", flush=True)
    asked = args.line_closing_silence
    asked = settings["recognition"]["line_closing_silence"] if asked is None else asked
    maker = EngineMaker(spec.key, threads, asked)
    silence = round(maker.recognizer.config.endpoint_config.rule2.min_trailing_silence, 3)  # what is in force
    settings["recognition"]["line_closing_silence"] = silence
    one_sentence = settings["lines"]["one_sentence_per_line"]
    print(f"A line closes after {silence:g} s of silence after speech; one sentence per line "
          f"{'on' if one_sentence else 'off'}.", flush=True)
    print(f"Playing the public test slice through a session for {args.minutes:g} minutes, both sources, "
          f"translation {'on' if provider else 'off'} ...", flush=True)
    samples = read_wav_16k(wav)
    tap, spoken = TokenTap(maker.recognizer), SpokenTimes()
    maker.recognizer = tap  # the model's word times, read as each step decodes (tools/spoken_times.py)
    result = measure(args.minutes * 60, settings, lambda source: TimedEngine(maker(source), source, tap, spoken,
                                                                             one_sentence),
                     samples, out=lambda line: print(line, flush=True), provider=provider, usage=usage, spoken=spoken)
    billed = usage.counts(provider.name)["characters"] - billed_before if provider else 0
    print("Scoring one pass of the slice ...", flush=True)
    error_rate = slice_error_rate(maker, samples, slice_reference(slice_dir()))
    found = verdicts(result.timer, result.cpu_percent, result.memory_mb, result.seconds / 60, silence)
    target = final_target(silence)
    lines = {source: sum(d.source == source for d in result.timer.finals) for source in (PC_AUDIO, MICROPHONE)}
    print(f"\nCPU: {cpu_name()}, {os.cpu_count()} logical processors; {threads} recognition threads; "
          f"{lines[PC_AUDIO]} PC audio lines, {lines[MICROPHONE]} microphone lines, "
          f"{result.echoes_dropped} echoes dropped.")
    for name, delays in (("Partial", result.timer.partials), ("Final", result.timer.finals)):
        print(f"{name} delay by ten minutes (90th percentile): "
              + ", ".join(f"{w['from_minute']}-{w['from_minute'] + 10} min {w['p90']:.2f} s" for w in windows(delays)))
    print("Final delay by how the line ends:")
    for ending, s in by_ending(result.timer.finals, target).items():
        print(f"  {ending}: {s['count']} lines ({s['count'] / len(result.timer.finals):.0%}), {s['within']:.0%} "
              f"within {target:g} s; median {s['median']:.2f} s, 90th percentile {s['p90']:.2f} s, worst {s['worst']:.2f} s")
    print(f"Mixed error rate on one pass of the slice: {error_rate:.1%}")
    if provider:
        print(f"Translation: {result.timer.sent} lines sent, {billed} characters billed; notices: "
              + (", ".join(kind for _, kind in result.timer.translation_notices) or "none"))
    print(report_text(found))
    record = {"minutes": round(result.seconds / 60, 2), "cpu": cpu_name(), "logical_processors": os.cpu_count(),
              "threads": threads, "line_closing_silence": silence, "one_sentence_per_line": one_sentence,
              "targets": {"partial": PARTIAL_TARGET, "final": target, "translation": TRANSLATION_TARGET},
              "lines": lines, "final_by_ending": by_ending(result.timer.finals, target), "slice_error_rate": round(error_rate, 4), "echoes_dropped": result.echoes_dropped,
              "partial": summary(result.timer.partials, PARTIAL_TARGET),
              "final": summary(result.timer.finals, target),
              "partial_windows": windows(result.timer.partials), "final_windows": windows(result.timer.finals),
              "notices": result.timer.notices,
              "translation": summary(result.timer.translations, TRANSLATION_TARGET) if provider else None,
              "translation_sent": result.timer.sent, "not_translated": result.timer.not_translated,
              "characters_billed": billed, "translation_notices": [k for _, k in result.timer.translation_notices], "cpu_percent": round(result.cpu_percent, 1),
              "memory_mb": round(result.memory_mb), "verdicts": [asdict(v) for v in found]}
    saved = data_root() / "pc-test" / f"pipeline-timing-{time.strftime('%Y-%m-%d_%H-%M-%S')}.json"
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(f"Saved (numbers only): {saved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
