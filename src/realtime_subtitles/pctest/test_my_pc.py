"""Test my PC: which setup keeps up on this PC, and what to change (audio-and-recognition.md RE6, RE7).

It measures the app as it really runs -- the speech model loaded once and
shared by both sources, 480 ms chunks, audio fed at the live pace -- with the
public test slice playing on each source, for 10 minutes per run (RE4: a
laptop slows down under sustained load). Settings Contract row 18 sets the
order: 2 threads with both sources; if that is too slow, 1 thread with both;
if that is still too slow, one source only, with whichever thread count was
faster. It stops at the first setup that keeps up and recommends it.

The real-time factor is the time the recognizer works divided by the length
of the audio: at most 0.5 per stream keeps up with room to spare (RE4). The
accuracy is the mixed error rate on the slice: Chinese by character, English
by word. Nothing here keeps any text the recognizer heard: a measurement
holds numbers only.
"""

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

from realtime_subtitles.infra.wording import t
from realtime_subtitles.pctest import speed
from realtime_subtitles.pctest.runner import SPEED_BAR, TestItem, run_candidate
from realtime_subtitles.pctest.scoring import Score
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, MICROPHONE, PC_AUDIO, Engine

MINUTES = 10  # per run, both sources running (RE4)
MOST_RUNS = 3
BOTH = (PC_AUDIO, MICROPHONE)
ONE = (PC_AUDIO,)  # the slice plays on one source; either source would load the PC the same


@dataclass(frozen=True)
class Setup:
    threads: int
    sources: tuple[str, ...]

    @property
    def label(self) -> str:
        threads = threads_text(self.threads)
        return t("{threads}, both sources", threads=threads) if len(self.sources) > 1 else \
            t("{threads}, one source only", threads=threads)


def threads_text(count: int) -> str:
    return t("1 thread") if count == 1 else t("{count} threads", count=count)


@dataclass(frozen=True)
class Measurement:
    setup: Setup
    real_time_factors: dict[str, float]  # by source
    max_lag_seconds: float
    cpu_percent: float
    peak_memory_mb: int
    error_rate: float  # the mixed error rate on the slice

    @property
    def worst(self) -> float:
        return max(self.real_time_factors.values())

    @property
    def passes(self) -> bool:
        return self.worst <= SPEED_BAR


@dataclass(frozen=True)
class Advice:
    passed: bool
    threads: int  # the thread count to use
    one_source: bool  # run one source at a time
    text: str


def next_setup(done: list[Measurement]) -> Setup | None:
    """The setup to measure next, or None: the last one kept up, or every setup has been tried."""
    if not done:
        return Setup(2, BOTH)
    if done[-1].passes or len(done) >= MOST_RUNS:
        return None
    if len(done) == 1:
        return Setup(1, BOTH)
    faster = min(done, key=lambda measurement: measurement.worst)
    return Setup(faster.setup.threads, ONE)


def recommend(done: list[Measurement]) -> Advice:
    """What to change, from the first setup that kept up."""
    kept_up = next((measurement for measurement in done if measurement.passes), None)
    if kept_up is None:
        return Advice(False, 1, True, t("This PC is too slow for live subtitles with this model, even with one "
                                        "source and 1 thread. A faster PC is what is left."))
    setup = kept_up.setup
    if len(setup.sources) == 1:
        return Advice(True, setup.threads, True,
                      t("Run one source at a time, with {threads}: switch off PC audio or the microphone (the tray has "
                        "both switches).", threads=threads_text(setup.threads)))
    if setup.threads == 1:
        return Advice(True, 1, False, t("Use 1 thread (Settings, Sources, Recognition): both sources then keep up."))
    return Advice(True, setup.threads, False, t("This PC keeps up with the default settings: {setup}.", setup=setup.label))


def measure(setup: Setup, engines_for: Callable[[int, tuple[str, ...]], dict[str, Engine]], item: TestItem,
            seconds: float, paced: bool = True) -> Measurement:
    """One run: each source of the setup plays the slice, its engine loaded with the setup's threads."""
    engines = engines_for(setup.threads, setup.sources)
    wall, cpu = time.perf_counter(), time.process_time()
    result = run_candidate(engines, {source: [item] for source in setup.sources}, seconds, CHUNK_SECONDS, paced)
    wall, cpu = time.perf_counter() - wall, time.process_time() - cpu
    total = sum(result.scores.values(), Score(0, 0))
    return Measurement(
        setup,
        {source: round(stream.real_time_factor, 3) for source, stream in result.speed.items()},
        round(max(stream.max_lag_seconds for stream in result.speed.values()), 2),
        round(speed.cpu_percent(cpu, wall, os.cpu_count() or 1), 1),
        round(speed.peak_memory_bytes() / 2**20),
        round(total.rate, 4),
    )


def run(measure_one: Callable[[Setup], Measurement], tell: Callable[[tuple], None] = lambda event: None) -> list[Measurement]:
    """Measure setup after setup until one keeps up or all are tried; tell ("started" | "measured", number, ...)."""
    done: list[Measurement] = []
    while (setup := next_setup(done)) is not None:
        tell(("started", len(done) + 1, setup))
        done.append(measure_one(setup))
        tell(("measured", len(done), done[-1]))
    return done


# --- how far it is: lines for a console; for the window (--report), the same events as fields ---

def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def duration(seconds: float) -> str:
    """'10 minutes', '1 minute', '6 min 10 s'."""
    minutes, rest = divmod(round(seconds), 60)
    if rest:
        return t("{minutes} min {seconds} s", minutes=minutes, seconds=rest)
    return t("1 minute") if minutes == 1 else t("{minutes} minutes", minutes=minutes)


def run_label(number: int, setup: Setup) -> str:
    return t("Run {number} of up to {most}: {setup}", number=number, most=MOST_RUNS, setup=setup.label)


def run_line(number: int, setup: Setup, seconds: float) -> str:
    return t("Run {number} of up to {most}: {setup}, {duration} ...", number=number, most=MOST_RUNS, setup=setup.label,
             duration=duration(seconds))


def tick_text(elapsed: float, total: float) -> str:
    return t("{elapsed} of {total}", elapsed=_clock(min(elapsed, total)), total=_clock(total))


def tick_line(elapsed: float, total: float) -> str:
    return f"  {tick_text(elapsed, total)}"


def run_event(number: int, setup: Setup) -> dict:
    return {"run": number, "threads": setup.threads, "sources": list(setup.sources)}


def tick_event(elapsed: float, total: float) -> dict:
    return {"elapsed": round(min(elapsed, total)), "total": round(total)}


def progress_line(event: dict) -> str:
    return json.dumps(event)


def progress_of(line: str) -> dict | None:
    """A run's start or a tick of its clock, as the command prints them for the window; None for any other line."""
    try:
        event = json.loads(line)
    except ValueError:
        return None
    return event if isinstance(event, dict) and ("run" in event or "elapsed" in event) else None


# --- the report and the saved result ---

def _speed_line(number: int, measurement: Measurement) -> str:
    factors = ", ".join(t("{factor:.2f} PC audio", factor=factor) if source == PC_AUDIO else
                        t("{factor:.2f} microphone", factor=factor)
                        for source, factor in measurement.real_time_factors.items())
    verdict = t("keeps up") if measurement.passes else t("too slow")
    return t("Run {number}, {setup}: real-time factor {factors} -- {verdict} (at most {bar:.2f} keeps up); lag at most "
             "{lag:.1f} s; CPU {cpu:.0f}%; memory at most {memory} MB", number=number, setup=measurement.setup.label,
             factors=factors, verdict=verdict, bar=SPEED_BAR, lag=measurement.max_lag_seconds,
             cpu=measurement.cpu_percent, memory=measurement.peak_memory_mb)


def report_details(done: list[Measurement], model_name: str, cpu: str, processors: int, seconds: float) -> list[str]:
    """The report's numbers, a line each (blank between groups): the window shows them below the advice."""
    return [
        t("Model: {model}", model=model_name),
        t("This PC: {cpu}, {processors} logical processors", cpu=cpu, processors=processors),
        t("Each run plays the public test slice on each source at the live pace for {duration}. The real-time factor "
          "is the time recognition takes per second of audio.", duration=duration(seconds)),
        "",
        *(_speed_line(number, measurement) for number, measurement in enumerate(done, 1)),
        t("Accuracy on the public test slice: {rate:.1%} mixed error rate (Chinese by character, English by word)",
          rate=done[0].error_rate),
        t("Chunk size: {milliseconds:.0f} ms, the only size this version ships.", milliseconds=CHUNK_SECONDS * 1000),
    ]


def report_text(done: list[Measurement], advice: Advice, model_name: str, cpu: str, processors: int, seconds: float) -> str:
    """The report a console shows: the numbers, then the advice."""
    return "\n".join([*report_details(done, model_name, cpu, processors, seconds), "",
                      t("Recommendation: {advice}", advice=advice.text)])


def result_record(done: list[Measurement], advice: Advice, model_key: str, cpu: str, processors: int, seconds: float) -> dict:
    """What is saved: the PC, each run's numbers and the advice -- never any text the recognizer heard."""
    return {
        "model": model_key,
        "cpu": cpu,
        "logical_processors": processors,
        "minutes_per_run": round(seconds / 60, 2),
        "runs": [
            {"threads": m.setup.threads, "sources": list(m.setup.sources), "real_time_factors": m.real_time_factors,
             "max_lag_seconds": m.max_lag_seconds, "cpu_percent": m.cpu_percent, "peak_memory_mb": m.peak_memory_mb,
             "error_rate": m.error_rate}
            for m in done
        ],
        "recommendation": {"passed": advice.passed, "threads": advice.threads, "one_source": advice.one_source},
    }
