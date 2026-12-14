# Proposals for the instruction files (2026-12-14)

**For:** the manager of the instruction files (`CLAUDE.md`, `AGENTS.md`,
`GEMINI.md` and `.workflow-references/`), which agents may not change.
**From:** the builder agent, at Josh's request.
**Status:** answered on 2026-12-14 (`21c1a58`, merged in `b12fdab`). The
manager adopted proposals 1, 2, 4 and 6 as written. For proposal 3 they
chose option B: each final line against the limit of what closed it, with
the silence + 1.2 s for lines the silence closed. Proposal 5 became
stricter: a session is set aside only when a record taken during it shows
the other program's load overlapping the fall-behind. Step 3 now also
measures with translation on. The rest of this page is kept as it was
sent.

Josh asked for two things: bring RE8 in line with the comma cut they adopted
on 2026-12-14, and restate the Step 3 delay targets so the chosen model can
meet them on this PC. Each proposal below gives what the files say now,
what was measured, and the change, so it can be weighed on its own.

## Summary

| # | Where | Proposal |
|---|---|---|
| 1 | RE8; the Settings Contract row in `phase-1-discovery.md`; the M3 gate | A comma cuts at once when the part before it is wider than 30 (Josh, 2026-12-14) |
| 2 | Step 3, partial target | 90% of words within **1.2 s**, not 1.0 s |
| 3 | Step 3, final-line target | 90% of lines within **2.5 s of the line's last word**, a fixed number, not "the line-closing silence + 1.0 s" |
| 4 | Step 3, translation target | Keep it as written: measured 92% within 1.5 s (passes) |
| 5 | Step 3, method | A run that another program slowed down is set aside, recorded, and run again |
| 6 | TR7 | Say whether "about 600 finals an hour" is per stream |

## Where the numbers come from

Six 10-minute sessions on 2026-12-13 and 2026-12-14, on Josh's PC (Intel
i7-8550U, 8 logical processors): X-ASR-zh-en, streaming, 480 ms chunks, 2
recognition threads, one sentence per line on, translation off except in
section 4's run. The public
test slice played through a session on both streams. Tool:
`tools/measure_pipeline.py`, which times each word from its own latest
timestamp, as Step 3 now says. Full results: [test_report.md](test_report.md).

"p90" below means the 90th percentile: 90% of words or lines were at or
under it. A target "90% within N s" passes exactly when p90 is under N.

## 1. RE8: the early comma cut

**Now (RE8, "Where to cut"):** a sentence is cut at a comma only once it
grows wider than 40, after its last comma that keeps the first part within
40. A sentence with no such comma stays whole until it ends.

**Josh's change (built 2026-12-14):** a comma cuts its sentence
the moment it appears when the part before it is wider than 30. The 40 rule
stays as the fallback, for a sentence that passes 40 with no comma past 30.

**Measured** (same 10-minute session, only the cut rule changed):

| | Only the 40 rule | With the cut at 30 |
|---|---|---|
| Comma lines | 10 | 13 |
| Comma lines: median from the last word to the screen | 3.73 s | 2.19 s |
| Comma lines within 2.2 s | 10% | 54% |
| All final lines within 2.2 s | 84% | 85% |

A comma piece used to wait for whatever was spoken between its comma and
the sentence's 41st unit. Most sentences in this slice are short, so the
gain is small here; in one of the two PC-test videos the median sentence is
31 wide, so talks gain more. Josh judged the translation no worse: a piece
wider than 30 is a whole clause (15 or more English words, or 30 or more
Chinese characters).

**Proposed RE8 text** for the comma part of "Where to cut":

> A comma -- ，、；： at once; , ; : only before a space, so "1,000" stays
> whole -- cuts its sentence the moment it appears when the part before it
> is wider than 30, a Chinese character counting as 1, an English word or a
> number as 2; punctuation and spaces count 0. A sentence that grows wider
> than 40 with no such comma is cut after its last comma that keeps the
> first part within 40, in the first partial where it grows wider than 40,
> and the rest is cut the same way. A cut never moves. A stretch with no
> comma stays whole until its next comma or its end.

**Also:**

- `phase-1-discovery.md`, the Settings Contract row "One sentence per
  line": "one wider than 40 is cut at a comma" becomes "a comma past 30
  cuts at once, and one wider than 40 is cut at its last comma that fits".
- The M3 gate's example (commas at 25 and 35, cut after 35) still holds.
  Suggested extra examples: a comma at 31 cuts at once, one at exactly 30
  does not, and a comma after a stretch wider than 40 cuts there.

## 2. The partial target

**Now:** 90% of words on screen within 1.0 s of being spoken.

**Measured:** it misses, by about the same amount in every run.

| Run (translation off) | Within 1.0 s | Median | p90 | Worst |
|---|---|---|---|---|
| Silence 1.2 s, cut at 40 | 71% | 0.91 s | 1.09 s | 1.88 s |
| Silence 1.2 s, cut at 30 | 73% | 0.91 s | 1.09 s | 1.88 s |
| Silence 1.1 s | 72% | 0.91 s | 1.09 s | 1.89 s |
| Silence 1.0 s | 70% | 0.91 s | 1.10 s | 1.88 s |

**Why it cannot reach 1.0 s:** the computer is not the limit (CPU 15%,
real-time factor 0.17). The known steps add up to about 0.4 s: waiting for
the word's 480 ms chunk to fill (0.24 s on average, up to 0.48 s), decoding
it (about 0.08 s), and the window's refresh (up to 0.04 s). The rest of the
0.91 s median is the model's own delay before it writes a word, which no
app setting changes. The only lever is a
smaller chunk, which RE2 rules out: X-ASR's model card gives 160 ms chunks
about a third more errors (LibriSpeech "other" 7.57 to 10.17; WenetSpeech
meeting 9.31 to 12.04; read 2026-12-09).

The earlier report's 92% pass ([performance-report.md](performance-report.md))
came from the first-written method. The restated method times each word
from its own latest timestamp, which is about 0.1 s stricter on the same
audio. The app did not get slower.

**Proposal:** 90% of words within **1.2 s**. Today's p90 is 1.09-1.10 s,
so it passes with about 0.1 s to spare, and a real slowdown still fails:
in a run that Windows Update slowed down (section 5), p90 rose to 1.94 s.
With translation on (section 4's run), p90 was 1.10 s and 69% were within
1.0 s, still under 1.2 s.

## 3. The final-line target

**Now:** 90% of lines within the line-closing silence + 1.0 s of the line's
last word: 2.2 s at the 1.2 s silence (Settings Contract row 19).

**Measured:**

| Line-closing silence | Within the target | Median | p90 | Lines ending at a sentence end |
|---|---|---|---|---|
| 1.2 s, cut at 30 (the app now) | 85% within 2.2 s | 1.96 s | 2.23 s | 56% |
| 1.2 s, cut at 40 | 84% within 2.2 s | 1.97 s | 2.27 s | 57% |
| 1.1 s | 75% within 2.1 s | 1.94 s | 2.19 s | 52% |
| 1.0 s | 75% within 2.0 s | 1.87 s | 2.11 s | 45% |

**Two problems with the current form:**

- **It rewards a slower setting.** The target moves with the silence, but
  most lines do not. At 1.0 s, lines reached the screen 0.10 s sooner, yet
  the share fell from 84% to 75%. A longer silence would raise the share
  while every line closed by a pause got slower.
- **Most lines never wait for the silence.** A line that ends at a sentence
  end closes when the model writes its end mark: a median of 1.0 s after
  the line's last word, at every line width (69 lines on one pass of the
  slice). Its delay does not depend on the silence at all.

**Proposal A (recommended):** 90% of final lines within **2.5 s of the
line's last word**, one fixed number. Today's p90 is 2.23-2.27 s. It
measures what the reader waits for, and a longer silence would show as
slower, which it is. The tool already reports the share by how each line
ends, so a slow group stays visible.

**Proposal B:** split the target by how a line closes. Lines closed at a
mark as they stream (sentence end or comma): within 2.5 s of the last word.
Lines closed by a pause: within the silence + 1.2 s. Measured p90 for pause
lines is the silence + 1.00-1.07 s at all three silences, so + 1.0 s sits
on the edge.

## 4. The translation target

**Now:** 90% of translation lines within 1.5 s of their final line
appearing (free provider, normal network).

**Measured 2026-12-14** (10 minutes, Microsoft, the app as merged, at
about 2:20 at night, UTC+8): **92% within 1.5 s; median 0.34 s, p90
1.35 s, worst 3.00 s**; 228 lines translated, none lost, 6,775 characters
billed.

**Proposal:** keep this target as written. It passes, and it is reckoned
from the right moment: the final line showing.

**One caution:** on 2026-12-11, about 1 in 8 requests to Microsoft took
2-7 s (made-up sentences, `MEMORY.md`). That did not show in this run, but
it would hold the share to about 88% at most. If a later run misses, the option is to
target the app's own part (from the final line showing to the request
leaving, and from the reply arriving to the screen) and record Microsoft's
reply time beside it.

## 5. A run another program slowed down

**Now:** Step 3 does not say what to do with one.

**What happened:** in the first 1.1 s run, Windows Update started
downloading 5 minutes in. Both streams fell behind for up to 75 s; the app
showed its falling-behind mark and then caught up. Its worst word took
29.8 s, and the p90 was 1.94 s for words and 3.61 s for lines. The rerun was
clean.

**Proposal:** add to the Step 3 method: "A run during which a stream fell
behind because of another program's load is set aside, recorded with its
cause, and run again. Endurance is judged by the app catching up."

## 6. TR7's "about 600 finals an hour"

TR7 says to assume about 600 finals an hour for the cost estimate. The
hour run (two streams) gave 1,348 lines. The PC-test videos give about 360
and 640 sentences an hour on one stream. The early comma cut adds a few more.
**Proposal:** say whether 600 is per stream, so the estimate doubles when
both streams translate.
