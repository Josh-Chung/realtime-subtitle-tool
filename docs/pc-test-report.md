# PC test report

The PC test chooses the recognition model on the target PC
(`.workflow-references/audio-and-recognition.md` RE4). This report holds every
candidate's numbers. `MEMORY.md` holds only the chosen model, the date and a
link here.

**Status: done (2026-12-10).** The gate run passed. RE4's decision rule
picked X-ASR-zh-en, the default, and Josh approved it, with one loaded model
shared by both streams.

## The PC

Intel Core i7-8550U (4 cores, 8 threads; the spec's design target), 15.9 GB
RAM, Windows 11 Pro build 26300. Two threads per recognizer, 480 ms chunks.

## Candidates (RE3)

Licenses and sources are in [third-party-licenses.md](third-party-licenses.md);
file pins are in
[`models.toml`](../src/realtime_subtitles/recognition/models.toml).

| Key | Model | How it decodes | License |
|---|---|---|---|
| `x-asr-zh-en-480ms` (default) | X-ASR-zh-en, streaming, 480 ms chunks, float32 | Streaming: partials and finals | Apache-2.0 |
| `zipformer-bilingual-zh-en-2023-02-20` | sherpa-onnx bilingual zh-en streaming Zipformer, int8 encoder and joiner, plus the CT-Transformer zh-en punctuation model (int8) | Streaming: partials and finals; punctuation added to finals | Apache-2.0 (both) |
| `sense-voice-small-2024-07-17` | SenseVoice-Small, int8, with Silero VAD | Phrase by phrase: finals only, one language guess per phrase | FunASR Model License 1.1 (tested only; shipped only if it wins and Josh then accepts it); Silero VAD MIT |

## Test set

| Part | What | Reference text |
|---|---|---|
| Public slice | 67 "mixed" clips from ASCEND's test split (every 5th in clip-id order), 300.6 s of speech, 367.6 s with gaps; cut by [`tools/make_ascend_slice.py`](../tools/make_ascend_slice.py) | ASCEND's own transcripts: 1,057 tokens |
| Josh's own speech | The reading script read on Focusrite Input 1, recorded with `--record 330` on 2026-12-10: 328.3 s | The reading script, marked by Josh to match the recording (a deviation from RE4 approved by Josh): `~~words~~` were not said, `==words==` were added. The recording stops in line 40, so the rest of the script is struck: 627 tokens |
| PC audio | 300.0 s of typical PC audio, recorded on 2026-12-10 | None: played for load only |

The recordings and their reference text stay in the data folder's `pc-test/`,
never in the repository (B1).

## Method

- **Mixed error rate:** each Chinese character and each English word is one
  token; errors are the edit distance to the reference; punctuation, letter
  case and full-width forms do not count
  ([`scoring.py`](../src/realtime_subtitles/pctest/scoring.py)). Each
  recording is scored whole against its whole reference.
- **Real-time factor:** recognizer busy time over audio time, per stream,
  with both streams running at once
  ([`speed.py`](../src/realtime_subtitles/pctest/speed.py)). The gate feeds
  audio at the live pace; "fast" runs feed it as fast as possible, which
  loads the CPU harder than a real session.
- **Streams:** each stream repeats its recordings, 2 s apart, for 10
  minutes, never stopping before its first pass ends; only the first pass is
  scored. Until 2026-12-12 a stream played on to the end of a pass, as in
  the gate run: the microphone stream played Josh's speech, then the public
  slice (699.9 s); the PC-audio stream played the PC audio twice (604.0 s).
- **CPU and memory:** each candidate runs in its own process; CPU is the
  process's share of all 8 logical cores; memory is its peak working set,
  which includes Python and the loaded test audio (loading both recordings
  alone peaks at 201 MB).
- **Decision rule:** RE4's, as code
  ([`runner.py`](../src/realtime_subtitles/pctest/runner.py) `decide`).
- **Command** (the paths are the data folder's recordings and script):

  ```sh
  python -m realtime_subtitles.pctest --minutes 10 --own-speech <voice.wav> --own-reference <reading-script.md> --pc-audio <pc_audio.wav> --shared-too
  ```

## Gate results (2026-12-10, live pace, both streams 10 minutes or more)

| Candidate | Mixed error rate | Public slice | Josh's speech | RTF PC audio | RTF microphone | Worst lag | CPU % | Peak memory |
|---|---|---|---|---|---|---|---|---|
| `x-asr-zh-en-480ms`, two copies | 10.0% | 10.1% | 9.9% | 0.193 | 0.186 | 0.42 s | 19 | 1,537 MB |
| `zipformer-bilingual-zh-en-2023-02-20` | 22.0% | 23.1% | 20.3% | 0.094 | 0.092 | 0.17 s | 15 | 920 MB |
| `sense-voice-small-2024-07-17` | 15.5% | 16.2% | 14.3% | 0.066 | 0.056 | 1.32 s | 3 | 897 MB |
| `x-asr-zh-en-480ms`, shared | 10.0% | 10.1% | 9.9% | 0.171 | 0.167 | 0.11 s | 11 | 914 MB |

Errors over 1,684 tokens: X-ASR 169 (107 on the slice, 62 on Josh's speech),
SenseVoice 261, the bilingual Zipformer 371. Every candidate passes the
speed bar (0.5) and the CPU target (50%). The chosen model's real-time factor
line, as the run printed it:

```text
| x-asr-zh-en-480ms, shared | 10.0% | 10.1% | 9.9% | 0.171 | 0.167 | 0.11 | 11 | 914 |
```

## Decision

- **Model: `x-asr-zh-en-480ms`** (X-ASR-zh-en, streaming, 480 ms chunks).
  RE4's rule: the lowest mixed error rate of the candidates that pass the
  speed bar, lowest on both the public slice and Josh's speech. Approved by
  Josh, 2026-12-10.
- **One loaded model, shared by both streams**, each stream with its own
  sherpa-onnx stream state and thread. Two copies peaked at 1,537 MB, the
  whole app's 1.5 GB limit before the window and translator exist; shared,
  914 MB with identical text and a lower real-time factor, CPU and lag. This
  deviates from CA1's "its own recognizer"; Josh chose it, 2026-12-10. What
  it costs: both streams share one endpoint setting, switching a stream off
  frees no memory, and a backlog on one stream slows the other.
- **Regression baseline:** the public slice decoded alone in 480 ms chunks
  scores 108 errors in 1,057 tokens (10.2%); inside the gate's microphone
  stream it scored 107, because the decoder carries context across
  recordings.
  [`test_chosen_model.py`](../tests/pctest/test_chosen_model.py) fails if
  the chosen model does worse.

## Findings

- **Sharing is safe to run:** a blind second opinion (2026-12-10) picked
  sharing, rated clear, after reading sherpa-onnx's source: decoding writes
  only the stream passed in, and sherpa-onnx's own websocket server shares
  one recognizer across worker threads. A stress test decodes on two threads
  at once, three times, and matches a single stream's text.
- **Candidate 2** dropped "Four score and seven years ago" from the test WAV,
  right after the switch from Chinese; it writes English in capitals, and the
  punctuation model put a Chinese full stop after English text.
- **Candidate 3** gives no partials: each phrase appears only after it ends
  (worst lag 1.32 s), which works against the 1.0 s targets for partial text
  and final lines (Step 3).
- **X-ASR's language guess:** it gives none, which leaves TR3's tie rule
  (equal Chinese characters and English words) to be settled at M4.
  SenseVoice gives one per phrase.
- **RE4 open item:** X-ASR's text-format setting does not change its
  punctuation (settled at M1, 2026-12-09).
- **X-ASR punctuates as it streams (RE4, RE8; measured 2026-12-13):** its
  sentence-end marks appear in its partials, before its line closes, so one
  sentence per line can close pieces early. On the public slice, decoded in
  the app's 480 ms chunks, 20 of its 28 lines held a sentence end in the
  final, and all 20 already showed one in a partial before the line closed;
  the other 8 held none. Of the 69 sentence lines cut from them, 41 closed
  early from a partial and 28 with the engine's final. Counts only; no text
  was printed or kept.
- **Two bugs the gate found, fixed before the final run:**
  - `--record` lost sound when the data folder sat on a USB hard disk: each
    write ran in the thread that reads the device, so a waking or busy disk
    blocked it and the device dropped what it could not hold (0.2 to 4.8 s
    of microphone sound per run; 26 silence-filled gaps, 2.9 s, in the PC
    audio). Writing now has its own thread, and lost microphone sound is
    reported. The PC-audio recording above predates the fix; it is played
    for load only.
  - Loading a whole recording took about 5.2 GB inside the resampler, so
    every candidate's peak memory read 5,672 MB. Long inputs now go through
    in steps.
- **A first gate run (2026-12-10, 12:43) is superseded:** its reference still
  held about 143 tokens the recording never reached, and its memory column
  was the loading spike.
- **Echo guard (CA6):** the microphone file from the PC-audio session is not
  in the data folder, so M3 records PC audio through the speakers again to
  tune the echo guard.

## Echo-guard tuning (M3, 2026-12-10)

CA6's starting values were tuned on one speakers-on recording, 6 minutes of
both sources (`--record 360`, kept outside the repository with the other
PC-test recordings). A talk video played through the laptop's own speakers
at 48% volume; the microphone (Focusrite Input 1) heard it at a peak of
-34 dBFS without speech, and X-ASR transcribed that echo almost as fully as
the PC audio itself (56 units against 55 in a 10 s check). Josh read 12
unmarked lines of the reading script (2-5, 8, 10, 15, 16, 18-21), about half
over the video and half in pauses, and said four short replies (好的, 对, OK,
谢谢).

Method: both files decoded once in alternating 480 ms chunks, as the two
live threads run, and cleaned as the stream worker does; then replayed
through the real coordinator at each setting. A microphone line counts as
Josh's when it matches the script, as the replies when it is made of them,
and as echo otherwise. Counts only.

| Similarity | Window | Echoes dropped | Josh's lines kept | Wrong drops | Replies kept |
|---|---|---|---|---|---|
| 0.5-0.8 | 3, 5 or 8 s | 10 of 10 | 12 of 12 | 0 | yes |
| 0.9 | 3, 5 or 8 s | 9 of 10 | 12 of 12 | 0 | yes |

- Josh's lines all scored under 0.5 similarity to the nearby PC text; the
  echoes scored 0.7 and up, most 0.8 or more. The starting values (0.8,
  5 s, 4 units) sit in the safe range with the widest margin on Josh's side,
  so they are kept unchanged (Settings Contract row 9).
- The four replies were said close together, so the recognizer joined them
  into one 6-unit line with no likeness to the PC text, and it was kept. The
  rule for a short line on its own (under 4 units, dropped only on a
  whole-line match) was not exercised here; the echo-guard table test
  covers it.
- One recording, one room, one video: re-tune if echoes slip through with
  other speakers or a louder room.

### Re-tuned for one sentence per line (2026-12-11)

[One sentence per line](one-sentence-per-line.md) closes shorter lines on
both sources, so the evaluation was run again on the same recording,
through the real coordinator, with each source's lines cut as the app now
cuts them (counts only). Here each microphone line is counted, so the counts
differ from the table above; the PC audio gave 45 lines instead of 15.

| Similarity | Echoes dropped | Josh's lines kept | Wrong drops | Replies kept |
|---|---|---|---|---|
| 0.8 | 30 of 32 | 18 of 18 | 0 | yes |
| 0.7 | 31 of 32 | 18 of 18 | 0 | yes |
| 0.5-0.6 | 32 of 32 | 18 of 18 | 0 | yes |

- The two echoes missed at 0.8 are short lines in which the recognizer
  heard a few words differently (similarity 0.69 and 0.78): in a short line
  each wrong word weighs more. A wider window (8 or 10 s) changed nothing.
- Josh's lines now score up to 0.38 against nearby PC text (0.12 before),
  as a short line matches a few PC words by chance more easily.
- Josh chose 0.6: it drops every echo here and keeps a clear gap above
  Josh's lines. The window (5 s) and the short-line rule (4 units) are
  unchanged (Settings Contract row 9).

## Earlier runs (superseded by the gate run)

### Preliminary (2026-12-10, fast, public slice only)

| Candidate | Mixed error rate | RTF PC audio | RTF microphone | CPU % (fast) | Peak memory |
|---|---|---|---|---|---|
| `x-asr-zh-en-480ms` | 10.2% | 0.260 | 0.259 | 90 | 1,423 MB |
| `zipformer-bilingual-zh-en-2023-02-20` | 24.8% | 0.109 | 0.109 | 90 | 806 MB |
| `sense-voice-small-2024-07-17` | 15.9% | 0.076 | 0.076 | 48 | 780 MB |

Each stream played the 367.6 s slice once. Both streams recognize the same
slice here, so the error rate counts it twice.

### Live-pace rehearsal (2026-12-10, X-ASR, public slice only)

The default model at the live pace, two copies against one copy shared by
both streams (`--shared-too`), one pass of the slice per stream (6.1 min):

| Run | Mixed error rate | RTF PC audio | RTF microphone | Worst lag | CPU % | Peak memory |
|---|---|---|---|---|---|---|
| `x-asr-zh-en-480ms`, two copies | 10.2% | 0.185 | 0.188 | 0.16 s | 20 | 1,423 MB |
| `x-asr-zh-en-480ms`, shared | 10.2% | 0.167 | 0.167 | 0.15 s | 11 | 801 MB |

Both pass the speed bar (0.5) and the CPU target (50%).
