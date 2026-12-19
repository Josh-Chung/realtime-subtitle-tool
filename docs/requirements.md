# Requirements

The product statement and the confirmed Settings Contract for version 1.
The rules behind each row live in the entry file (`CLAUDE.md`) and the
companion files in `.workflow-references/`. The values the app loads are in
[`config/defaults.toml`](../config/defaults.toml).

## Product statement

1. **Captures** PC audio (WASAPI loopback of the default output device) and
   one microphone, as two independent streams that only listen.
2. **Recognizes** speech locally, free and streaming, in English and Chinese,
   including both inside one sentence. A PC test on the user's own PC picks
   the model.
3. **Translates** each final online: Microsoft Translator's free tier by
   default; paid AI translation (Claude, or an OpenAI-compatible service)
   only when the user switches it on, with the estimated cost shown first.
4. **Shows** a floating, always-on-top window with each original line and
   its translation line beneath. **Saves** a transcript file (plain text or
   SRT) and an audio file (MP3) only when the user turns saving on.
5. **Never** sends audio off the PC -- only final subtitle text goes to the
   translator -- never switches to a paid provider by itself, and never
   changes a device setting (B1-B3).

## Settings Contract

Confirmed by the user on 2026-12-09: every default as listed, with the
microphone on Input 1.

| # | Setting | Default | Rule |
|---|---------|---------|------|
| 1 | Language pair | English and Chinese | TR2 |
| 2 | Translator | Microsoft Translator free tier (F0); paid translation off | TR4, B2 |
| 3 | Paid provider and model, if wanted | Claude (preset Claude Haiku 5.5, `claude-haiku-5-5`), or GPT (`gpt-6-luna`), Grok (`grok-4.3`), DeepSeek (`deepseek-flash`), Custom (base URL, model, key) -- each preset verified on its provider's pages 2026-12-10, with sources and prices in `src/realtime_subtitles/translation/presets.py` | TR5, B4 |
| 4 | How keys are provided | Typed into settings, stored in Windows Credential Manager; for Claude, an empty key uses the SDK's default credentials | TR9 |
| 5 | Microphone | Windows' default recording device, remembered by name | CA1 |
| 6 | Input channel | Input 1 on a multi-channel interface (Input 2 or Both on request) | CA2 |
| 7 | Sources | PC audio and microphone both on at Start | CA1, SE2 |
| 8 | Start a session at launch | Off: the app opens stopped | SE1 |
| 9 | Echo guard | On: containment similarity at least 0.6 within 5 seconds; a final under 4 words or characters is dropped only on a whole-line match; tuned 2026-12-10 on a speakers-on recording, then re-tuned 2026-12-11 with one sentence per line on, when Josh lowered the similarity from 0.8 to 0.6 ([pc-test-report.md](pc-test-report.md)); "mute microphone while PC audio plays" off | CA6 |
| 10 | Window | Dark glass theme, bottom center of the main screen, three line pairs, unlocked | DI1-DI3 |
| 11 | Hotkeys | Ctrl+Alt+S start/stop session; Ctrl+Alt+H show/hide the window; Ctrl+Alt+M microphone on/off, also while the window is locked or hidden (added 2026-12-18, [source-switches.md](source-switches.md)); Ctrl+Alt+T look up the selected text, with or without a session (added 2026-12-19, [selection-translation-prd.md](selection-translation-prd.md)) -- checked at registration, and a combination Windows refuses is reported for the user to replace | DI4 |
| 12 | Transcript saving | Off; when on, plain text on and SRT off | TF1, TF2 |
| 13 | Audio saving | Off; when on, one mixed MP3 per session | AF1, AF2 |
| 14 | Save folder | `Documents\Realtime Subtitles\` | SF1 |
| 15 | PC test plan | A licensed public code-switching slice, about 5 minutes of the user's mixed speech, 5 minutes of PC audio; about 30-45 minutes of the user's time | RE4 |
| 16 | Clean up repeats and fillers | On, both sources: stumble repeats and the filler sounds 呃, um, uh, er, erm leave every line before it is shown, translated or saved; anything unsure stays (added 2026-12-10) | [repeated-word-cleanup.md](repeated-word-cleanup.md) |
| 17 | One sentence per line | On, both sources: each line holds one sentence; a comma cuts at once when the part before it is wider than 30 units (added 2026-12-14), and a sentence still wider than 40 is cut at its last comma that fits. Off: a line ends at the line-closing silence (row 19) or at 20 s at most (sherpa-onnx 2.0.4's default length limit, read from the installed library 2026-12-12). Switched in Settings (Sources, Recognition) or the tray; applies at once, at the end of the line in progress, so no word is lost or doubled; a note says it is better off for music, whose lyrics it cuts mid-phrase (added 2026-12-12) | [one-sentence-per-line.md](one-sentence-per-line.md) |
| 18 | Recognition threads | 2: the CPU threads the speech model uses, shared by both sources (the PC test's setting on the design-target laptop). 1 for a PC that Test my PC finds too slow: it measures 2 threads with both sources, then 1 thread, then one source only, 10 minutes each, stopping at the first that passes, and offers that setting in one click (one source only: the user picks which to turn off). Only 1 or 2: nothing has shown more threads help. Changed in Settings (Sources, Recognition); read when a session starts. Chunk size stays at 480 ms, the only size this version ships (added 2026-12-12) | RE4, RE6, RE7 |
| 19 | Line-closing silence | 1.2 s: the silence after speech that closes a line, on either source -- X-ASR's default in sherpa-onnx 2.0.4, read from the installed library 2026-12-10 and again 2026-12-13. The app sets it itself each time the model loads, so a library update cannot change it. Not in Settings; read when a session starts. Kept at 1.2 s by Josh on 2026-12-13 after measured runs at 0.8 s and 1.0 s ([performance-report.md](performance-report.md)) (added 2026-12-13) | CA4, RE4, Step 3 |
| 20 | Interface language | Follow Windows: Simplified Chinese when Windows' display language is a Simplified Chinese one, Traditional Chinese when it is a Traditional one (Taiwan, Hong Kong, Macao), English otherwise; or English, 简体中文 or 繁體中文, chosen in Settings, General. A change applies at the next start, and Restart now is beside it. Names, device names, the subtitle text, logs, the console tools and the marks inside saved files stay as they are (added 2026-12-18, [interface-language.md](interface-language.md)) | Issue #5 |
| 21 | Read by copying | Ask first: when a program cannot share its selection, the lookup popup offers each time to read it by copying (default button No); Read it by copying copies this once, Always read it by copying sets Yes, and Settings, General changes it (Ask first, Yes, No) (Josh, 2026-12-19). Never in a terminal, an editor holding one, Kindle (Ctrl+C copies nothing there) or a program run as administrator. The copy is removed from clipboard history and the clipboard put back (added 2026-12-19, [selection-translation-prd.md](selection-translation-prd.md)) | Issue #7 |
| 22 | Tell when a copy pushes out a clipboard history entry | On: after a copy that pushed the oldest entry out of a full clipboard history (25 entries), the popup says so; its Don't tell me again turns this off, and Settings, General turns it back on (Josh, 2026-12-19) | Issue #7 |
| 23 | Save lookups | Off; when on, each translated lookup is added to `lookups_YYYY-MM-DD.txt` in the save folder: its time, the text and its translation, a part hidden from the translator saved as `[hidden]`; the file is only ever added to; switched in the tray menu and in Settings, Saving (added 2026-12-19, [selection-translation-prd.md](selection-translation-prd.md)) | Issue #7 |
| 24 | Subtitle window shown | Yes; remembered: the app starts with the window shown or hidden as it was left (the tray's Show subtitle window, Ctrl+Alt+H, a click on the tray icon), and starting a session shows it (added 2026-12-19, [selection-translation-prd.md](selection-translation-prd.md)) | Issue #7 |

Keys never go in this table, in `config/defaults.toml` or in any other file;
they go in Windows Credential Manager (TR9).
