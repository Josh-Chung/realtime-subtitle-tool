# Product testing report

So far this report holds Step 3's performance measurements against its
targets as restated on 2026-12-13 (`.workflow-references/phase-2-execution.md`
Step 3). The milestone gates' evidence is in
[`MEMORY-archive.md`](../MEMORY-archive.md); the earlier runs, against the
targets as first written, are in [performance-report.md](performance-report.md).

## Step 3 performance (2026-12-13)

**Status: partial text and final lines miss their targets; load passes.
The translation line and endurance were not run under the restated
targets.**

### What played

- **Audio:** the public ASCEND code-switching slice, the PC test's licensed
  test set ([pc-test-report.md](pc-test-report.md)), looped for 10 minutes
  through a real session -- stream workers, engines, line cutting, cleanup,
  echo guard and coordinator -- from two stand-in devices at 48 kHz, two
  channels, in 10 ms packets: PC audio from the slice's start, the
  microphone from halfway, so the echo guard hears two different talks.
  Nothing was played aloud or recorded.
- **Tool:** `tools/measure_pipeline.py --minutes 10`, which times what the
  window would show as Step 3 says: each word once, from its own latest
  timestamp from the model; each final line from its last word, or from
  the engine line's last word for a piece cut from the engine line's final;
  each delay plus the window's 40 ms timer. Only numbers were kept.
- **PC:** the design-target laptop, an Intel Core i7-8550U (8 logical
  processors), plugged in, the app closed.
- **Settings:** the Settings Contract's defaults. X-ASR, 480 ms chunks, 2
  recognition threads; **line-closing silence 1.2 s** (row 19); **one
  sentence per line on** (row 17); translation **off** in this run.

### Results (10 minutes, both streams; 112 PC audio lines, 113 microphone lines)

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Partial text on screen | 90% of words within 1.0 s | 71% | 0.91 s | 1.09 s | 1.88 s | 3,404 words | FAIL |
| Final line | 90% of lines within 1.2 + 1.0 = 2.2 s | 84% | 1.97 s | 2.27 s | 4.51 s | 225 lines | FAIL |
| Translation line | 90% within 1.5 s of its final line | -- | -- | -- | -- | -- | NOT RUN (translation off) |
| Endurance | 60 minutes, no growing backlog | -- | -- | -- | -- | -- | NOT RUN (10 minutes) |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 14.9% CPU, 861 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

No stream fell behind; no echo was dropped.

The final lines, by their last mark:

| Ends with | Lines | Within 2.2 s | Median | 90th percentile | Worst |
|---|---|---|---|---|---|
| a sentence end | 128 (57%) | 84% | 1.98 s | 2.24 s | 2.37 s |
| a comma (a long sentence cut) | 10 (4%) | 10% | 3.73 s | 4.15 s | 4.51 s |
| no mark (a pause, or the 20 s limit) | 87 (39%) | 92% | 1.95 s | 2.20 s | 2.36 s |

### What the numbers show

- **Timing each word is stricter than timing each partial.** The hour-long
  run earlier the same day timed one delay per partial, from its newest
  word, and found 92% within 1 s. A partial that adds several words at
  once -- one 480 ms chunk's worth -- shows its earlier words later after
  they were spoken, and now each of them counts.
- **A sentence-end line closes when the model writes its end mark, not
  when its last word is spoken.** X-ASR punctuates as it streams, but the
  mark often arrives with later words: on one unpaced pass of the slice,
  40 of 69 lines' last word came more than 0.5 s before the partial that
  showed the line's end. The earlier method timed such a line from that
  partial's newest word, and found a median of 0.92 s; timed from the
  line's own last word, the median is 1.98 s.
- **A comma cut cannot meet the target.** RE8 makes the cut in the first
  partial where the sentence grows wider than 40, so the words past the
  comma up to that width are spoken before its line can close.
- **Lines closed by a pause** sit near the target: 92% within 2.2 s.

### Experiment: a comma cuts at once past 30 (2026-12-14)

Josh's idea, tested without changing the app: a comma cuts its line the
moment it appears if the part before it is wider than 30, instead of
waiting for the sentence to pass 40 (RE8). Today's 40 rule stayed as the
fallback. The same 10-minute run as above, with only the cutting rule
patched in the measuring process.

| | Today's rule | Comma past 30 |
|---|---|---|
| Final lines within 2.2 s | 84% (225 lines) | 85% (228 lines) |
| Comma lines | 10, 10% within; median 3.73 s, worst 4.51 s | 13, 54% within; median 2.19 s, worst 3.81 s |
| Sentence-end lines within 2.2 s | 84% (128) | 85% (128) |
| No-mark lines within 2.2 s | 92% (87) | 90% (87) |
| Words within 1.0 s | 71% | 73% |

The rule does not change when words show, so the partial share's move (71%
to 73%) is the difference between two runs of the same audio; the
sentence-end and no-mark lines moved by as much. Against that, the comma
lines closed about 1.5 s sooner at the median, and three more lines were
cut at a comma. The final-line share moved by one point, within that
difference: most misses are sentence-end lines, which this rule does not
touch.
