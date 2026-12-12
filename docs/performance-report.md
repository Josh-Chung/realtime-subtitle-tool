# Performance report

The performance targets of PHASE 2 Step 3
(`.workflow-references/phase-2-execution.md`), measured on the user's PC.
This report holds the numbers, the method and its limits; `MEMORY.md` holds
only the outcome and a link here.

**Status: measured 2026-12-13; one target fails.** Partials, endurance, CPU
and memory pass. The final line misses its 1.0 s target by design of the
end-of-sentence rule (below); what to do about it is Josh's decision. The
translation line is not measured yet: it needs Josh's Microsoft key.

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
  played or recorded, and translation is off.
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
| Partial text on screen within 1.0 s of the word | **Pass** | 92% within; median 0.79 s, 90th percentile 0.99 s, worst 1.15 s; 11,214 words |
| Final line within 1.0 s of the speaker pausing | **Fail** | 57% within; median 0.99 s, 90th percentile 2.02 s, worst 2.38 s; 1,348 lines |
| Translation line within 2.5 s of the sentence ending | Not measured | needs Josh's Microsoft key |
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

A line closes in one of two ways. With one sentence per line on (the
default), a line that ends at a sentence end closes as soon as the model
writes it. A line that ends only because the speaker stopped waits for the
model's end-of-sentence rule: sherpa-onnx's default needs **1.2 s of
silence** after speech (`rule2_min_trailing_silence = 1.2`, read from the
installed sherpa-onnx 2.0.4 on 2026-12-13), and the app hears audio in
480 ms chunks, so such a line can never arrive within 1.0 s of the pause.

The tool does not record which way each line closed, so this explanation is
inferred, not measured: 57% of the lines arrived within 1 s, while the
slowest tenth took 2.02 s or more, up to 2.38 s.

What the user sees: the words are already on screen, as a partial, within
about 1 s; it is the line's closing -- and with it the start of its
translation -- that comes later. So the translation line's 2.5 s target is
at risk too.

## Limits of the method

- The capture threads read stand-in devices: the real WASAPI path is not in
  these numbers (it was tested at M3, and a real session is part of the
  hands-on check).
- The test slice is a recording of conversation, not this user's speech.
- A delay is counted from the model's time for the last token, which can sit
  slightly before the word's acoustic end.
- The tool's own feeding and its copy of the slice count in CPU and memory,
  so both read a little high; the session's clock starts a few milliseconds
  before the tool's, so each delay reads that much low.
