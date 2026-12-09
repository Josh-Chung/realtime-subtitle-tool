# PC test report

The PC test chooses the recognition model on the target PC
(`.workflow-references/audio-and-recognition.md` RE4). This report holds every
candidate's numbers. `MEMORY.md` holds only the chosen model, the date and a
link here.

**Status: in progress.** The results below are preliminary: the public slice
only, fed as fast as possible. The gate run (live pace, both streams for
10 minutes or more, with Josh's own recordings) has not run yet, and no model
has been chosen.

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

| Part | What | Reference text | Status |
|---|---|---|---|
| Public slice | 67 "mixed" clips from ASCEND's test split (every 5th in clip-id order), 300.6 s of speech, 367.6 s with gaps; cut by [`tools/make_ascend_slice.py`](../tools/make_ascend_slice.py) | ASCEND's own transcripts | Ready |
| Josh's own speech | About 5 minutes of the reading script, read on Focusrite Input 1 (`--record`) | The reading script, corrected to what was actually said (a deviation from RE4 approved by Josh) | Not recorded yet |
| PC audio | About 5 minutes of typical PC audio, recorded at the same time on both sources | Optional; without one it is played for load only | Not recorded yet |

The recordings and their reference text stay in the data folder's `pc-test/`,
never in the repository (B1).

## Method

- **Mixed error rate:** each Chinese character and each English word is one
  token; errors are the edit distance to the reference; punctuation, letter
  case and full-width forms do not count
  ([`scoring.py`](../src/realtime_subtitles/pctest/scoring.py)). Each
  recording is scored whole against its whole reference.
- **Real-time factor:** recognizer busy time over audio time, per stream,
  with both streams running at once, each with its own engine
  ([`speed.py`](../src/realtime_subtitles/pctest/speed.py)). The gate feeds
  audio at the live pace; "fast" runs feed it as fast as possible, which
  loads the CPU harder than a real session.
- **CPU and memory:** each candidate runs in its own process; CPU is the
  process's share of all 8 logical cores, memory its peak working set.
- **Decision rule:** RE4's, as code
  ([`runner.py`](../src/realtime_subtitles/pctest/runner.py) `decide`).
- **Command:** `python -m realtime_subtitles.pctest` (add `--own-speech`,
  `--own-reference`, `--pc-audio` for the gate run).

## Preliminary results (2026-12-10, fast, public slice only)

| Candidate | Mixed error rate | RTF PC audio | RTF microphone | CPU % (fast) | Peak memory |
|---|---|---|---|---|---|
| `x-asr-zh-en-480ms` | 10.2% | 0.260 | 0.259 | 90 | 1,423 MB |
| `zipformer-bilingual-zh-en-2023-02-20` | 24.8% | 0.109 | 0.109 | 90 | 806 MB |
| `sense-voice-small-2024-07-17` | 15.9% | 0.076 | 0.076 | 48 | 780 MB |

Each stream played the 367.6 s slice once. Both streams recognize the same
slice here, so the error rate counts it twice.

## Live-pace rehearsal (2026-12-10, X-ASR, public slice only)

The default model at the live pace, two copies against one copy shared by
both streams (`--shared-too`), one pass of the slice per stream (6.1 min):

| Run | Mixed error rate | RTF PC audio | RTF microphone | Worst lag | CPU % | Peak memory |
|---|---|---|---|---|---|---|
| `x-asr-zh-en-480ms`, two copies | 10.2% | 0.185 | 0.188 | 0.16 s | 20 | 1,423 MB |
| `x-asr-zh-en-480ms`, shared | 10.2% | 0.167 | 0.167 | 0.15 s | 11 | 801 MB |

Both pass the speed bar (0.5) and the CPU target (50%). This is a rehearsal:
the gate run is at least 10 minutes per stream, with Josh's recordings.

## Findings so far

- **Memory:** two X-ASR recognizers take 1,348 MB just to load, against a
  1.5 GB budget for the whole app. One X-ASR model shared by both streams,
  each with its own sherpa-onnx stream state and thread, measured 744 MB
  peak against 1,369 MB for two separate recognizers, the same speed
  (88.1 s against 88.9 s for 2 x 368 s), and identical text. CA1 asks for
  "its own recognizer" per stream, so sharing needs Josh's decision: Josh
  chose to decide after the gate run, which measures both. A blind second
  opinion (2026-12-10) picked sharing, rated clear, after reading
  sherpa-onnx's source: decoding writes only the stream passed in, and
  sherpa-onnx's own websocket server shares one recognizer across worker
  threads. A stress test now decodes on two threads at once, three times,
  and matches a single stream's text.
- **Candidate 2** dropped "Four score and seven years ago" from the test WAV,
  right after the switch from Chinese; it writes English in capitals, and the
  punctuation model put a Chinese full stop after English text.
- **Candidate 3** gives no partials: each phrase appears only after it ends,
  which works against the 1.0 s partial-text target (Step 3).
- **X-ASR's language guess:** it gives none, which leaves TR3's tie rule
  (equal Chinese characters and English words) to be settled at M4.
  SenseVoice gives one per phrase.
- **RE4 open item:** X-ASR's text-format setting does not change its
  punctuation (settled at M1, 2026-12-09).

## Decision

Pending the gate run.
