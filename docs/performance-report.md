# Performance report

The performance targets of PHASE 2 Step 3
(`.workflow-references/phase-2-execution.md`), measured on the user's PC.
This report holds the numbers, the method and its limits; `MEMORY.md` holds
only the outcome and a link here.

> **Targets since restated.** Everything below was measured against Step 3's
> targets as they stood on 2026-12-13. Later that day the instruction files'
> manager restated them, in answer to this report's last section (commit
> `2ae8ccf`). The partial and final targets now name a 90% share, the final
> line is timed after the line-closing silence, and the translation line
> from its final line appearing, within 1.5 s. A re-measure against them,
> recorded in `docs/test_report.md` as Step 3 now asks, is pending.

**Status: measured 2026-12-13; with translation on, the app's default,
three targets miss.** Endurance, CPU and memory pass.

- **Final line:** misses its 1.0 s target, and a shorter silence after
  speech makes it miss by more. Josh decided on 2026-12-13 to keep the
  silence at 1.2 s and accept the miss, and to pass the target's conflict
  with the instruction files to their manager (the last section).
- **Translation line:** misses its 2.5 s target (67% within), measured with
  Microsoft and Josh's key. Open.
- **Partials:** pass with translation off (92% within 1 s), but miss by a
  hair with it on (85%). Open.

## The PC

Intel Core i7-8550U (8 logical processors; the spec's design target), the
same PC as the [PC test](pc-test-report.md). X-ASR-zh-en, streaming, 480 ms
chunks, 2 recognition threads, at the Settings Contract's defaults. The
code is version 0.1.0's.

## Method

[`tools/measure_pipeline.py`](../tools/measure_pipeline.py), run for 60
minutes with the app closed:

```
.venv/Scripts/python tools/measure_pipeline.py --minutes 60
```

- **What plays:** the public test slice (six minutes of English and Chinese
  conversation), looped, through a real session: the stream workers, the
  engines, line cutting, cleanup, the echo guard and the coordinator. PC
  audio plays from the slice's start, the microphone from halfway through,
  so the echo guard hears two different talks (it dropped none).
- **The devices are stand-ins:** each hands out 10 ms packets of 48 kHz
  stereo as fast as a device would capture them, so the app's own
  conversion to 16 kHz is part of the load. No device is opened, nothing is
  played or recorded, and translation is off, except in the run "With
  translation on" below.
- **What is timed,** from the UI queue as the window reads it, plus the
  window's whole 40 ms timer (the worst case for the screen):
  - a partial: when a new word's partial arrives, against the time of that
    word's last token;
  - a final: when a line arrives, against the end of its last word -- the
    moment the speaker paused.
- **How it judges:** a delay target passes when at least 90% of its delays
  are within it (the table names no percentile, so the median, the 90th
  percentile and the worst are shown too). Endurance needs an hour, no
  falling-behind or stopped notice, and the partial delay's 90th percentile
  in the last ten minutes no more than 0.25 s above the first ten.

## Results

| Target | Result | Numbers |
|---|---|---|
| Partial text on screen within 1.0 s of the word | **Pass** with translation off; **fail** with it on (85% within, below) | 92% within; median 0.79 s, 90th percentile 0.99 s, worst 1.15 s; 11,214 words |
| Final line within 1.0 s of the speaker pausing | **Fail** | 57% within; median 0.99 s, 90th percentile 2.02 s, worst 2.38 s; 1,348 lines |
| Translation line within 2.5 s of the sentence ending | **Fail** | 67% within; median 1.64 s, 90th percentile 3.76 s, worst 6.10 s; 223 lines, none lost (10 minutes, Microsoft; below) |
| Endurance: both streams, 60 minutes, no growing backlog | **Pass** | no falling-behind or stopped notice; the partial delay's 90th percentile moved -0.02 s from the first ten minutes to the last |
| Load: average CPU at most 50% | **Pass** | 14.5% of all cores |
| Load: memory at most 1.5 GB | **Pass** | 862 MB peak |
| Accuracy | Reported | 10.1% mixed error rate on the public slice: the [PC test](pc-test-report.md)'s run of this model, shared by both streams, on this PC (2026-12-10) |

The delays, 90th percentile by ten minutes:

| Minutes | 0-10 | 10-20 | 20-30 | 30-40 | 40-50 | 50-60 |
|---|---|---|---|---|---|---|
| Partial | 1.00 s | 0.99 s | 0.99 s | 1.00 s | 0.99 s | 0.98 s |
| Final | 2.07 s | 2.09 s | 2.03 s | 1.97 s | 1.99 s | 1.97 s |

674 lines from each source; the run's numbers are saved in the data
folder's `pc-test` as `pipeline-timing-2026-12-13_02-23-07.json`. A 2-minute
trial before it gave the same picture (partials 91% within 1 s, finals 40%,
CPU 14.9%, 860 MB).

## Why the final line misses

The tool tags each line by its last mark (the text itself is never kept).
At the app's settings, in the 10-minute control run below:

| How the line ends | Share of lines | Within 1 s | Median | 90th percentile |
|---|---|---|---|---|
| A sentence end (。？！?! or an English full stop) | 57% | 66% | 0.92 s | 1.09 s |
| A comma (a sentence wider than 40, cut) | 4% | 100% | 0.79 s | 0.92 s |
| No mark | 39% | 18% | 1.94 s | 2.19 s |

- **A sentence end** closes the line as soon as the model writes the mark,
  and the mark reaches the screen about as late as any word does: a
  partial's median is 0.79-0.80 s. So even these lines sit right at 1.0 s.
- **No mark** means the model's end-of-sentence rule closed the line: after a
  pause, once there has been **1.2 s of silence** after speech
  (`rule2_min_trailing_silence = 1.2`, sherpa-onnx's default, read from the
  installed sherpa-onnx 2.0.4 on 2026-12-13), or mid-speech at its 20 s
  limit on one utterance (rule 3, also its default). Across the runs below,
  these lines' median sits 0.74-0.85 s above the line-closing silence. Part of
  that is the model hearing audio in 480 ms chunks (`CHUNK_SECONDS`, RE2's
  smallest); how the rest divides was not measured.

What the user sees: the words are on screen as a partial within about 1 s;
it is the line's closing -- and with it the start of its translation -- that
comes later. The run with translation on, below, shows what that costs.

## A shorter silence after speech (measured 2026-12-13)

Three 10-minute runs, one after another, with the same audio from the same
start, set by the tool's `--line-closing-silence` (the app itself was not changed): 0.8 s,
1.0 s, and 1.2 s as the control.

| Silence after speech | 0.8 s | 1.0 s | 1.2 s (the app's) |
|---|---|---|---|
| Final lines within 1 s | 26% | 35% | 49% |
| Final: median / 90th percentile / worst | 1.59 / 1.87 / 1.97 s | 1.11 / 1.97 / 2.11 s | 1.01 / 2.05 / 2.34 s |
| Lines ending at a sentence end | 29% | 45% | 57% |
| Lines with no mark: median | 1.65 s | 1.79 s | 1.94 s |
| Lines in 10 minutes | 234 | 225 | 225 |
| Partials within 1 s | 92% | 92% | 91% |
| Mixed error rate, one pass of the slice | 10.0% | 10.2% | 10.2% |
| CPU / peak memory | 14.3% / 862 MB | 14.3% / 862 MB | 14.3% / 860 MB |

- **A shorter silence makes the final target worse, not better:** fewer
  lines arrive within 1 s, because fewer end at a sentence end. That fits
  the model writing a sentence's closing mark only after some silence, so a
  shorter wait closes the line first, without it; when the mark arrives was
  not measured.
- The slowest lines get a little faster (90th percentile 2.05 to 1.87 s),
  the number of lines barely changes, and accuracy, partials and load do
  not move.
- **No value of this setting meets the target:** lines closed by a pause
  stay well above 1 s even at 0.8 s (median 1.65 s), and sentence-end lines
  sit at 1.0 s whatever the setting.

The share within 1 s also depends on which part of the slice plays, and with
many lines near 1.0 s small shifts move it: the hour gave 57%, this
10-minute control 49%, the first 2-minute trial 40%, all at 1.2 s. So only
runs of the same length and start compare. The three runs' numbers are in
the data folder's `pc-test` as `pipeline-timing-2026-12-13_13-40-30.json`
(0.8 s), `_13-51-44.json` (1.0 s) and `_14-02-59.json` (1.2 s).

## With translation on (measured 2026-12-13)

One 10-minute run with `--translate`, using the same audio from the same
start as the 10-minute control above:

- **Translator:** Microsoft Translator, free tier, with Josh's key read from
  Windows Credential Manager.
- **Sent:** only final text, as the app sends it.
- **Billed:** 6,771 characters.

| | Translation off (control) | Translation on |
|---|---|---|
| Partials within 1 s | 91% | **85%** |
| Partial: median / 90th percentile / worst | 0.79 / 0.99 / 1.15 s | 0.84 / 1.03 / 1.21 s |
| Final lines within 1 s | 49% | 41% |
| Final: median / 90th percentile / worst | 1.01 / 2.05 / 2.34 s | 1.06 / 2.08 / 2.42 s |
| Translation lines within 2.5 s | -- | **67%** |
| Translation: median / 90th percentile / worst | -- | 1.64 / 3.76 / 6.10 s |
| Lines translated / given up | -- | 223 / 0 (225 sent; 2 still waiting when the run ended) |
| CPU / peak memory | 14.3% / 860 MB | 17.4% / 869 MB |
| Mixed error rate, one pass of the slice | 10.2% | 10.2% |

- **The translation line fails: 67% within 2.5 s.** A translation is
  reckoned from the same moment as its line: the end of the last word. It
  cannot start until the line closes, and a line with no mark (closed by a
  pause or the 20 s limit) arrived at a median of 1.97 s in this run,
  leaving about 0.5 s for the trip to
  Microsoft and back. The run did not record each request's own trip, so how
  the misses divide between late lines and slow replies was not measured.
  The slowest (6.10 s) fit what was seen on 2026-12-11, when about 1 in 8
  requests to Microsoft took 2-7 s (`MEMORY.md`, the slow Microsoft replies
  in "Feature iterations waiting").
- **Partials slow down with translation on.** Both runs with translation
  (this one, and a 30-second trial: 83%) kept fewer partials within 1 s than
  every run without it (91-92%, six runs from 1 to 60 minutes). The
  medians, 90th percentiles and worst cases each moved by 0.03-0.08 s, and
  CPU rose 3 points. Why was not measured. A likely cause: the translator's
  threads compete with recognition for Python's global interpreter lock
  (one Python thread runs Python code at a time). The CPU itself had room:
  17.4% in use.
- Accuracy and memory did not move.

Translation is on by default, so this run is closer to real use than the
others. The run's numbers are in the data folder's `pc-test` as
`pipeline-timing-2026-12-13_15-23-22.json`.

## Limits of the method

- The capture threads read stand-in devices: the real WASAPI path is not in
  these numbers (it was tested at M3, and a real session is part of the
  hands-on check).
- The test slice is a recording of conversation, not this user's speech.
- A delay is counted from the model's time for the last token, which can sit
  slightly before the word's acoustic end.
- One 10-minute run with translation, at one time of day, through this
  PC's proxy (`MEMORY.md`, Network): replies vary with the network.
- The tool's own feeding and its copy of the slice count in CPU and memory,
  so both read a little high; the session's clock starts a few milliseconds
  before the tool's, so each delay reads that much low.

## For the instruction files

Agents in this project may not change the instruction files (`CLAUDE.md`,
`AGENTS.md`, `GEMINI.md`, `.workflow-references/`). This section is for
their manager to weigh. It lists where the measurements above run into the
rules as written, and options for each. Nothing here has been changed.

### 1. The final-line target cannot be met under RE2 and the glossary

The rules involved:

- `phase-2-execution.md`, Step 3: "Final line | within 1.0 s of the speaker
  pausing".
- `audio-and-recognition.md`, RE2: "feed chunks of 480-960 ms, not 160 ms".
- `glossary.md`, final: "closed when the speaker pauses".

The conflict: closing a line at a pause means waiting until the silence is
long enough to count as one. On this PC, a line closed that way arrived
0.74-0.85 s (median) after the silence wait itself ended. To land within
1.0 s, the wait would have to be about 0.2 s. A wait that short was not
measured, but the shorter waits that were, 0.8 and 1.0 s, already did
worse than 1.2 s (the section above). Even lines that close at a sentence end, with no wait
at all, arrive at about 0.92 s (median) and 1.09 s (90th percentile). That
is the model's delay for any word: partials show the same 0.8 s median. So
with X-ASR at 480 ms chunks, no setting meets the target. A faster path
would need a different model or smaller chunks, and smaller chunks are
what RE2 rules out.

Options, for the manager to choose from or combine:

- **a. Split the target by how a line closes.** For example: a line that
  closes at a sentence end, within a stated time of its last word; a line
  closed by a pause, within a stated time of the line-closing silence plus the
  model's delay. What the measured system does today, for comparison
  (10-minute control, 1.2 s silence, 90th percentile): sentence end 1.09 s,
  comma 0.92 s, no mark (a pause or the 20 s limit) 2.19 s.
- **b. One looser number.** For example, "within N s of the speaker
  pausing", with N set from what users find acceptable. Today's whole-line
  numbers: 90th percentile 2.02 s and worst 2.38 s over an hour.
- **c. Keep 1.0 s as a goal, not a gate**, and route any work toward it
  through RE4 (a new candidate through the PC test). Note that RE2 would
  then need to allow smaller chunks, at the accuracy cost its own reason
  names.
- Whichever is chosen, the target needs to **say what it is reckoned from.**
  "The speaker pausing" has no measured moment; this tool uses the model's
  time for the line's last word (its last token).

### 2. The delay targets name no share

Step 3's three delay targets say "within N s" but not for how many words or
lines. The tool assumed 90% within, and reports the median, the 90th
percentile and the worst beside it. The partial target passes at 92%,
with its 90th percentile at 0.99 s, so the share chosen decides whether it
passes at all. Option: state the share in the table (for example "90% of
words within 1.0 s"), or state that the worst case must be within the
target.

### 3. The glossary's "final" predates one sentence per line

The glossary says a final is "closed when the speaker pauses". Since the
one-sentence-per-line decision (Decision Memory, 2026-12-11; its own row
notes this gap), a final also closes at each sentence end, and in the
control run 57% of lines closed that way. Option: add "or at a sentence
end, when one sentence per line is on" to the definition.

### 4. The translation target hangs on the final's

Step 3: "Translation line | within 2.5 s of the sentence ending (free
provider, normal network)". Translation starts only when a line closes. At
the 1.2 s silence, the slowest tenth of lines closed 2.05 s or more after
the pause (10-minute control), leaving under 0.5 s for the trip to
Microsoft and back. Measured with Microsoft on 2026-12-13: 67% of
translations within 2.5 s (the section "With translation on"). Option:
decide this target together
with the final line's, from the same moment; one way is a target for the
translation reckoned from the line's closing.
