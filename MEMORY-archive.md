# MEMORY-archive.md - Archived Project Memory

> **Scope:** rows moved out of `MEMORY.md` to keep it under 32 KB: Error
> rows once `Promoted` (a test or another structural guard now prevents
> them) or `Resolved`, and Cleanup Log lines older than the latest pass.
> Rows move verbatim, and each table keeps its order: new Error rows go on
> top, new log lines at the bottom. Not read at session start: search it
> (`grep -n`) before work where a past failure may matter. The rules of
> `MEMORY.md` hold here too: UTF-8, no emoji, nothing private (the
> repository is public).

---

## Error Memory (archived)

| Error | Context | Root Cause | Resolution | Date | Agent | Status |
|---|---|---|---|---|---|---|
| Model download in a clean Sandbox: CERTIFICATE_VERIFY_FAILED on all 4 files | First `--release` gate run | Python's own TLS check reads only roots already on the PC; a fresh Windows lacks Amazon Root CA 1 until Windows itself checks a site | `infra/pinned.py` checks through truststore (already bundled via httpx2); gate re-run passed | 2026-12-12 | Claude | Promoted (`tests/infra/test_pinned.py`) |
| The exe's console filled with Qt's "Negative sizes (432,-1) are not possible", about 30 at each start | Josh opened the exe | An empty help or warning line asked for its wrapped height, which Qt gives as -1 for empty text; run without a console, Qt prints nowhere we read, so it went unseen | No height when there is nothing to say; tests catch Qt's messages with `qInstallMessageHandler` | 2026-12-12 | Claude | Promoted (test_settings_window) |
| Speech after a long silence lost its first 2-3 s (music paused) | Josh's live check | After 30 s+ of silence, a reset sherpa-onnx decoding state missed the next speech | An endpoint that heard nothing starts a fresh state, fed the latest chunk again (`fix/long-pause-drops-first-words`) | 2026-12-12 | Claude | Promoted (test_engine, test_candidates) |
| A theme change reached the screen only after a drag, while `grab()` tests passed | M5 review | `grab()` repaints fresh, missing on-screen bugs; a replaced shadow effect on a translucent window's child stopped repaints | One effect for the window's life; tests read screen pixels (`grabWindow`) | 2026-12-12 | Claude | Promoted (test_subtitle_window) |
| A stopped PC stream kept muting or echo-dropping microphone lines | Review | STOPPED left `_pc_open` set | Cleared like `SentenceClosed` (`fix/stopped-pc-sentence`) | 2026-12-11 | Claude | Promoted (test_coordinator) |
| `LiveSession.set_provider` written before its tests (M5 TDD slip) | Review | Its log line was unpinned | Test added (`fix/set-provider-tests`) | 2026-12-11 | Claude | Promoted (test_live) |
| Noise in the session MP3 (PC audio) | Live checks | (1) a soft-clipping limiter; (2) the CA4 watchdog filled silence while loopback lagged the clock; (3) PortAudio held only 22 ms, while a "10 ms" wait takes 15-24 ms | (1) look-ahead limiter; (2) silence only after 0.1 s with no packet; (3) a 200 ms buffer. Josh: clean | 2026-12-11 | Claude | Promoted (audio_file, stream_worker, record, watchdog, capture tests) |
| lameenc's `flush()` raised `RuntimeError` | An MP3 given no audio | LAME starts only at the first `encode()` | Flush only a fed encoder (`_fed`) | 2026-12-11 | Claude | Promoted (`tests/output/test_audio_file.py`) |
| Claude with no key or sign-in would crash `--translate-test` | No credentials | anthropic 2.19 raises `TypeError` at the first request | No credentials counts as a rejected key | 2026-12-10 | Claude | Promoted (`tests/translation/test_claude.py`) |
| The web-fetch tool cannot read OpenAI's docs | Verifying the GPT preset (B4) | Its proxy refuses developers.openai.com | Read them in Chrome (get_page_text) | 2026-12-10 | Claude | Resolved |
| First gate run: peak memory 5,672 MB | A whole recording resampled in one call | The resampler's weight array (5.2 GB) | Long inputs in 32,768-sample steps (tracemalloc test) | 2026-12-10 | Claude | Resolved |
| Josh's recording missed the script's last 4 lines (error rate read 31%) | `--record 330` | Length set too tight | Unrecorded part struck (9.9% after); "Recording now" prints; a minute to spare | 2026-12-10 | Claude | Resolved |
| `--record` lost sound on E: (a USB disk that sleeps) | Not on C: | WAV writes in the reading thread; a waking disk blocked it | A writer thread per file; disk writes stay off reading threads (the MP3's `add()` too) | 2026-12-10 | Claude | Promoted (`tests/app/test_record.py`; `tests/output/test_audio_file.py` slow-disk test) |
| The self-check crashed with `UnicodeEncodeError` | A Chinese device name, piped (cp1252) | Piped stdout uses the locale encoding | `write_report` shows "?" for what it cannot encode | 2026-12-09 | Claude | Promoted (`tests/app/test_selfcheck.py`) |
| The Sandbox gate waited on an empty `exit_code.txt` | `echo %ERRORLEVEL%> file` | cmd.exe reads the digit before `>` as a handle | `> file echo %ERRORLEVEL%` | 2026-12-09 | Claude | Promoted (`tests/packaging/test_sandbox_gate.py`) |
| First test-WAV cuts clipped words | Cut at token times | A streaming model times tokens up to 0.5 s late | Cut inside pauses found by loudness | 2026-12-09 | Claude | Resolved (`tests/fixtures/README.md`) |
| Closing the gate's Sandbox asked Josh to confirm | `taskkill` from the host | Sandbox's "are you sure" dialog | The run script ends with `shutdown /s /t 0` inside; never close it from the host | 2026-12-09 | Claude | Promoted (`tests/packaging/test_sandbox_gate.py`) |

---

## Cleanup Log (archived)

| Date | Action |
|---|---|
| 2026-12-10 | Size trigger: the Milestone status cell passed 2 KB; condensed to each gate's result and merge commit (details live in `docs/pc-test-report.md` and git history) |
| 2026-12-11 | Size trigger: new rows would have passed 32 KB; five promoted Error rows condensed to cause and fix |
| 2026-12-11 | Size trigger: the PC-audio gaps row would have passed 32 KB; three resolved Error rows condensed, then the MP3 noise's three causes merged into one row; for the waiting-features row, two promoted Error rows condensed; for the one-sentence decision, two more |
| 2026-12-11 | Size trigger: the echo-guard decision would have passed 32 KB; four promoted or resolved Error rows condensed to cause and fix |
| 2026-12-11 | Size trigger: the slow-replies waiting item would have passed 32 KB; five more promoted or resolved Error rows condensed |
| 2026-12-11 | Size trigger: for two review fixes, the MP3-noise and OpenAI-docs rows condensed |
| 2026-12-12 | Size trigger: Milestone status reworded for the sentence-line switch, all facts kept |
| 2026-12-12 | Size trigger: nine promoted Error rows merged into one, four resolved into another |
| 2026-12-12 | Archive (Josh's request): `MEMORY-archive.md` created; 15 Error rows moved there, the 13 merged earlier today restored to their full text from before that merge (`86cef9f`), with every earlier Cleanup Log line |
| 2026-12-12 | Size trigger: the threads-setting decision would have passed 32 KB; the promoted certificate Error row moved to the archive |
| 2026-12-13 | Size trigger (Step 3): Milestone row's repeat of a decision dropped, M6 text tightened |
