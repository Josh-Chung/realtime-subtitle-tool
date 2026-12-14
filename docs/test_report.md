# Product testing report

So far this report holds Step 3's performance measurements: against its
targets as restated on 2026-12-13, and, from "Step 3 as restated on
2026-12-14" on, against its targets as they stand now
(`.workflow-references/phase-2-execution.md` Step 3). The milestone gates' evidence is in
[`MEMORY-archive.md`](../MEMORY-archive.md); the earlier runs, against the
targets as first written, are in [performance-report.md](performance-report.md).

## Step 3 performance (2026-12-13)

**Status: partial text and final lines miss these targets; load passes.
The translation line passes (measured 2026-12-14, "With translation on"
below). Endurance was not run under the restated targets.** Step 3 was
restated again on 2026-12-14; see the last four sections for those
targets.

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
- **A comma cut cannot meet the target** (before the early comma cut of
  2026-12-14, below). RE8 makes the cut in the first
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
touch. Josh adopted the rule on 2026-12-14
([one-sentence-per-line.md](one-sentence-per-line.md), "The early comma
cut").

### Experiment: a shorter line-closing silence (2026-12-14)

Josh asked for 1.1 s and 1.0 s against today's 1.2 s, set for the run only
(`--line-closing-silence`); everything else as above. Each delay is the
time from a line's last word to the screen, so the rows compare what a
reader sees; the target moves with the silence.

| | 1.2 s (above) | 1.1 s | 1.0 s |
|---|---|---|---|
| All final lines: median, 90th percentile | 1.97 s, 2.27 s | 1.94 s, 2.19 s | 1.87 s, 2.11 s |
| Lines closed by a pause: count, median | 87, 1.94 s | 99, 1.89 s | 118, 1.81 s |
| Sentence-end lines: count, median | 128, 1.98 s | 117, 1.95 s | 101, 1.93 s |
| Comma lines: count, median | 10, 3.73 s | 8, 3.08 s | 6, 2.63 s |
| Lines that end at a sentence end | 57% | 52% | 45% |
| Within the target (silence + 1.0 s) | 84% of 2.2 s | 75% of 2.1 s | 75% of 2.0 s |
| Words within 1.0 s | 71% | 72% | 70% |
| Mixed error rate, one pass of the slice | 10.2% | 10.2% | 10.2% |

- **A shorter silence saves little:** at 1.0 s, the median line reaches the
  screen 0.10 s sooner and the 90th percentile 0.16 s sooner. Most lines
  end at a sentence end and close as the model writes its mark, which does
  not wait for the silence.
- **It cuts more lines mid-thought:** the share ending at a sentence end
  falls from 57% to 45%, and each line closed by a pause is translated
  without the rest of its sentence.
- **The target share falls** (84% to 75%), because the target shrinks with
  the silence while sentence-end lines do not get faster.
- **A first 1.1 s run was set aside:** Windows Update began downloading 5
  minutes in, and both streams fell behind for up to 75 s (the app showed
  its falling-behind mark, then caught up); its worst word took 29.8 s.
  The rerun above had no falling-behind.

Josh kept 1.2 s (2026-12-14). Proposals to restate the delay targets, so
they measure what a reader waits for, are in
[instruction-file-proposals-2026-12-14.md](instruction-file-proposals-2026-12-14.md).

## With translation on (2026-12-14)

**Status: the translation line passes: 92% within 1.5 s of its final
line.** Partial text and final lines still miss, by the same amounts as
with translation off.

The app as merged on 2026-12-14 (`8747b65`): the comma cut at 30, the
1.2 s line-closing silence, one sentence per line on. Everything else as in
"What played" above, with `--translate`: Microsoft Translator, its key read
from Windows Credential Manager, at about 2:20 at night (UTC+8).

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Partial text on screen | 90% of words within 1.0 s | 69% | 0.91 s | 1.10 s | 1.88 s | 3,404 words | FAIL |
| Final line | 90% of lines within 2.2 s | 85% | 1.97 s | 2.23 s | 3.82 s | 228 lines | FAIL |
| Translation line | 90% within 1.5 s of its final line | 92% | 0.34 s | 1.35 s | 3.00 s | 228 lines | PASS |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 15.3% CPU, 868 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

- **Sent:** 228 final lines, 6,775 characters billed; every line was
  translated, and no notice was shown.
- **Microsoft's slow replies did not show** in this run: the worst
  translation came 3.00 s after its line. On 2026-12-11, about 1 in 8
  requests took 2-7 s; that would have held the share to about 88% at
  most. One run at
  one time of night is not proof that they are gone.
- **Translating barely slowed partials this time:** 69% within 1.0 s and a
  90th percentile of 1.10 s, against 70-73% and 1.09-1.10 s in the four
  runs with translation off. The earlier report saw 0.03-0.08 s.
- **Final lines** match the run without translation (85% within 2.2 s,
  90th percentile 2.23 s).

The run's numbers are in the data folder's `pc-test` as
`pipeline-timing-2026-12-14_02-27-20.json`.

## Step 3 as restated on 2026-12-14

**Status: partial text, final lines, translation and load pass in this
10-minute run.** Endurance was run next ("The endurance run" below),
where the translation line failed.

Step 3 now times each word within 1.2 s, and each final line against the
limit of what closed it: 2.5 s for a piece cut as the text streams in (at
a sentence end, a comma past 30 or the 40 fallback) and for an engine line
the 20 s length limit closed; the line-closing silence plus 1.2 s (2.4 s)
for one the silence closed. A piece cut from an engine line's final takes
the engine line's limit. All lines share one 90% share. It is measured
with translation on.

The app as on `feature/restated-step3-rules` (`8f3c704`), the same as
merged on 2026-12-14 apart from the hourly cost estimate. The timing tool
reads the length limit (20 s) back from the model and records it with the
chunk size (480 ms). Everything else as in "What played" above, with
`--translate`: Microsoft Translator, its key read from Windows Credential
Manager, at about 3:50 at night (UTC+8).

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Partial text on screen | 90% of words within 1.2 s | 99.7% | 0.90 s | 1.09 s | 1.86 s | 3,404 words | PASS |
| Final line | 90% of lines within their own limit | 98% | 1.96 s | 2.24 s | 3.82 s | 228 lines | PASS |
| Translation line | 90% within 1.5 s of its final line | 98% | 0.24 s | 0.94 s | 1.88 s | 228 lines | PASS |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 14.8% CPU, 868 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

**Final lines by what closed them**, each against its own limit:

| Closed by | Lines | Limit | Within | Median | 90th percentile | Worst |
|---|---|---|---|---|---|---|
| A sentence end, as it streamed in | 128 (56%) | 2.5 s | 100% | 1.98 s | 2.25 s | 2.37 s |
| A comma past 30, as it streamed in | 9 (4%) | 2.5 s | 100% | 2.01 s | 2.26 s | 2.35 s |
| The 40 fallback, as it streamed in | 4 (2%) | 2.5 s | 0% | 3.44 s | 3.81 s | 3.82 s |
| The 20 s length limit | 38 (17%) | 2.5 s | 100% | 1.05 s | 1.47 s | 1.49 s |
| The line-closing silence | 49 (21%) | 2.4 s | 100% | 2.05 s | 2.20 s | 2.36 s |

- **The 40 fallback misses its limit by its nature.** It cuts at the last
  comma that fits only once the sentence has grown past 40 wide, so the
  piece's last word -- the one before that comma -- was spoken several
  words earlier. Its 4 lines are 2% of the run, so the share still
  passes.
- **Lines closed at the length limit show fastest.** The limit closes a
  line the moment it has run 20 s, without waiting for a pause; on the
  PC-test recordings such a line closed 0.5-1.4 s after its last word. A
  line the silence closed waits 1.2 s of silence first, so most of these
  38 lines (median 1.05 s) could not have been closed by the silence. The tool tells the two apart by how much audio the line ran
  (`tools/spoken_times.py`); the engine counts its clock in the same
  samples, and a test on the four PC-test recordings checks the rule
  against what the model must have done.
- **Translation came faster than in the run before** (98% within 1.5 s,
  90th percentile 0.94 s, against 92% and 1.35 s at about 2:20 the same
  night). Microsoft's speed varies; one more fast run is not proof that
  its slow replies are gone.
- **Sent:** 228 final lines, 6,768 characters billed; every line was
  translated, and no notice was shown. This month's Microsoft count is
  87,381 of the 2,000,000 free characters.
- **No stream fell behind.** The new per-program CPU log
  (`tools/process_load.py`) took 119 samples, one every 5 s. It put the
  tool's own share at 14.8% on average, the same as the tool's own CPU
  count; the busiest other program peaked at 10.1%.

The run's numbers, with the per-program CPU log, are in the data folder's
`pc-test` as `pipeline-timing-2026-12-14_03-50-57.json`.

## The endurance run (2026-12-14)

**Status: endurance passes, and so do partial text, final lines and load.
The translation line fails: 83% within 1.5 s, and 34 lines were never
translated. This run kept no record of the failures; the rerun below
did, and found why translations come late.**

The same app and settings as the 10-minute run above (`main` at
`1447889`), for 60 minutes with translation on (Microsoft), from about
9:30 to 10:30 in the morning (UTC+8).

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Endurance | 60 minutes, both streams, no growing backlog | -- | -- | -- | -- | -- | PASS: no stream fell behind or stopped; the partial delay's 90th percentile went from 1.09 s in the first ten minutes to 1.08 s in the last |
| Partial text on screen | 90% of words within 1.2 s | 99.8% | 0.90 s | 1.08 s | 1.91 s | 20,616 words | PASS |
| Final line | 90% of lines within their own limit | 97% | 1.94 s | 2.27 s | 6.65 s | 1,363 lines | PASS |
| Translation line | 90% within 1.5 s of its final line | 83% | 0.31 s | 2.00 s | 11.86 s | 1,363 lines | FAIL |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 14.5% CPU, 868 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

**Final lines by what closed them**, each against its own limit:

| Closed by | Lines | Limit | Within | Median | 90th percentile | Worst |
|---|---|---|---|---|---|---|
| A sentence end, as it streamed in | 767 (56%) | 2.5 s | 99% | 1.96 s | 2.27 s | 2.92 s |
| A comma past 30, as it streamed in | 67 (5%) | 2.5 s | 100% | 1.47 s | 2.21 s | 2.37 s |
| The 40 fallback, as it streamed in | 36 (3%) | 2.5 s | 3% | 3.79 s | 5.96 s | 6.65 s |
| The 20 s length limit | 250 (18%) | 2.5 s | 100% | 0.87 s | 1.40 s | 1.87 s |
| The line-closing silence | 243 (18%) | 2.4 s | 100% | 2.04 s | 2.27 s | 2.37 s |

- **Endurance holds.** Over the hour, the 90th percentile stayed between
  1.07 s and 1.09 s for words and between 2.22 s and 2.30 s for final
  lines in every ten minutes, and the tool's CPU share between 14.4% and
14.6%. Memory peaked at 868 MB, the same as in the 10-minute runs.
- **The translation line fails.** Of the 1,329 lines translated, 85% came
  within 1.5 s; the 34 never translated count as misses too, giving 83%
  of 1,363. Each of those 34 lines kept its original text with TR8's dim
  "not translated" mark after its attempts ran out; no notice is shown
  for them, by design. The worst line that was translated took 11.86 s.
- **Why is not known.** The translator logs each line it gives up on,
  with the error's kind and the attempts made (never the text), but the
  timing tool does not start the app's log file, so those records were
  lost. Slow replies from Microsoft (about 1 in 8 requests took 2-7 s on
  2026-12-11), a rate limit, or the network could each explain it; this
  run cannot tell them apart, nor whether the failures came together or
  were spread over the hour. The two 10-minute runs that passed were at
  night; this one was in the morning, and six times as long.
- **The 40 fallback** misses its limit by its nature, as above; here its
  36 lines are 3% of the run.
- **Sent:** 1,363 final lines, 39,858 characters billed. This month's
  Microsoft count is 127,239 of the 2,000,000 free characters.
- **No other program slowed the run.** The per-program CPU log took 716
  samples; it put the tool's own share at 14.5% on average, and one
  other program rose above 10% in 2 of the samples, at most 25.6%.

The run's numbers, with the per-program CPU log, are in the data folder's
`pc-test` as `pipeline-timing-2026-12-14_10-31-44.json`.

## The endurance rerun, with every translation attempt kept (2026-12-14)

**Status: endurance, partial text, final lines and load pass; the
translation line fails again, at 85% within 1.5 s, but no line was lost.
The cause is found: the connection to Microsoft closes after 5 s without
a request, and opening a new one takes about 1.5-2 s.**

The same app and settings (`main` at `1737197`), for 60 minutes with
translation on (Microsoft), from about 14:00 to 15:00 (UTC+8). The timing
tool now keeps every translation attempt (`tools/translation_record.py`)
and the app's log.

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Endurance | 60 minutes, both streams, no growing backlog | -- | -- | -- | -- | -- | PASS: no stream fell behind or stopped; the partial delay's 90th percentile stayed between 1.05 s and 1.08 s in every ten minutes |
| Partial text on screen | 90% of words within 1.2 s | 99.5% | 0.88 s | 1.07 s | 3.41 s | 20,627 words | PASS |
| Final line | 90% of lines within their own limit | 97% | 1.92 s | 2.26 s | 7.15 s | 1,356 lines | PASS |
| Translation line | 90% within 1.5 s of its final line | 85% | 0.30 s | 2.02 s | 9.80 s | 1,356 lines | FAIL |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 15.1% CPU, 868 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

The final lines by what closed them were much as in the first endurance
run: the 40 fallback's 36 lines (3%) again missed 2.5 s by nature, and
every other kind had 99-100% within its limit.

**Every line was translated.** The translator made 1,363 attempts for
1,356 lines. Only 7 attempts failed -- 3 `ConnectTimeout`, 2
`ConnectError` and 2 `ReadTimeout`, between minutes 14 and 34 -- and a
retry (TR8) rescued each. So the 34 lines lost in the morning came from
failures this afternoon did not repeat; their kind is still unknown.

**Translations are late because 203 attempts (15%) took over 1.5 s,**
spread evenly over the hour: each ten minutes had 27-40 of them and
80-88% of lines within 1.5 s. How long an attempt took depends on how
long the translator had been idle before it:

| Idle before the attempt | Attempts | Over 1.5 s | Median |
|---|---|---|---|
| None: another attempt was still waiting | 249 | 46% | 1.41 s |
| 0-3 s | 756 | 0.5% | 0.27 s |
| 3-5 s | 222 | 0.9% | 0.27 s |
| 5-5.5 s | 20 | 45% (all over 0.8 s) | 1.45 s |
| 5.5-15 s | 108 | 67% (all over 0.8 s) | 1.84 s |

The cliff at exactly 5 s matches the HTTP library: `httpx2` 2.18.1
closes a connection after 5.0 s without a request (its `Limits`
default, `keepalive_expiry = 5.0`, read from the installed package on
2026-12-14), and the Microsoft connector uses that default. A request on
an open connection takes about 0.27 s; one that must open a new
connection first takes about 1.5-2 s from this PC in the daytime. This PC
has a proxy set in Windows, and `httpx2` sends the requests through it,
so that time includes the trip through the proxy. An
attempt made while another is still waiting needs a second connection,
which has usually been idle longer than 5 s. The night runs, which
kept no attempts, probably passed because a new connection was quicker
at that time of day.

- **Sent:** 1,356 final lines, 40,882 characters billed. This month's
  Microsoft count is 168,121 of the 2,000,000 free characters.
- **No other program slowed the run:** no stream fell behind, and the
  tool's CPU share stayed between 14.4% and 16.3% in every ten minutes.

The run's numbers, with every attempt and the per-program CPU log, are
in the data folder's `pc-test` as
`pipeline-timing-2026-12-14_15-03-11.json`.

## With the connection kept open (2026-12-14)

**Status: the translation line passes in the daytime: 98% within 1.5 s.
Partial text, final lines and load pass too.** Endurance was not rerun:
it passed in both 60-minute runs above, and the fix changes only how the
Microsoft connector keeps its connection.

The fix (`fix/translation-keep-alive`, `697ab55`): the Microsoft
connector keeps an idle connection open for 120 s instead of `httpx2`'s
5 s. A 10-minute run with translation on (Microsoft), from about 16:00
to 16:10 (UTC+8), everything else as in the runs above.

| Measure | Target | Within | Median | 90th percentile | Worst | Timed | Result |
|---|---|---|---|---|---|---|---|
| Partial text on screen | 90% of words within 1.2 s | 99.7% | 0.92 s | 1.11 s | 1.88 s | 3,404 words | PASS |
| Final line | 90% of lines within their own limit | 98% | 1.97 s | 2.25 s | 3.82 s | 228 lines | PASS |
| Translation line | 90% within 1.5 s of its final line | 98% | 0.28 s | 0.70 s | 3.33 s | 228 lines | PASS |
| Load | CPU at most 50%, memory at most 1.5 GB | -- | -- | -- | -- | -- | PASS: 16.0% CPU, 869 MB |
| Accuracy | reported, no pass mark | -- | -- | -- | -- | -- | 10.2% mixed error rate on one pass of the slice |

**The 5 s cliff is gone.** Every attempt came back; 5 of 228 (2%) took
over 1.5 s, against 15% in the afternoon run, and the 90th percentile of
an attempt fell from 1.93 s to 0.69 s:

| Idle before the attempt | Before the fix (14:00) | With the fix (16:00) |
|---|---|---|
| None: another attempt was still waiting | 249 attempts, 46% over 1.5 s, median 1.41 s | 25 attempts, 8% over 1.5 s, median 0.34 s |
| 0-5 s | 978 attempts, 0.6% over 1.5 s, median 0.27 s | 176 attempts, 1.1% over 1.5 s, median 0.28 s |
| 5-15 s | 128 attempts, 63% over 1.5 s, median 1.77 s | 26 attempts, 0% over 1.5 s, median 0.27 s |

- An attempt made while another is still waiting is fast now too: the
  second connection it needs stays open between uses.
- **The final lines by what closed them** matched the first 10-minute
  run: the 40 fallback's 4 lines (2%) missed 2.5 s by nature, and every
  other kind had all its lines within its limit.
- **Sent:** 228 final lines, 6,772 characters billed. This month's
  Microsoft count is 174,893 of the 2,000,000 free characters.

The run's numbers, with every attempt, are in the data folder's
`pc-test` as `pipeline-timing-2026-12-14_16-12-02.json`.
