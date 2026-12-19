# Realtime Subtitle Tool

Live bilingual subtitles for everything your Windows PC plays and everything
your microphone hears: each line in the language it was spoken, with its
translation beneath it. Built for English and Chinese, including both inside
one sentence.

> **Status: version 0.1.0 is released**
> ([download](https://github.com/Josh-Chung/realtime-subtitle-tool/releases/tag/v0.1.0),
> 2026-12-13). The specification, the default settings, the project setup,
> milestone M1 (capture, recognition and a packaged app that decodes a test
> recording), milestone M2 (the PC test chose the recognition model),
> milestone M3 (the live pipeline), milestone M4 (translation), milestone M5
> (the subtitle window, tray, settings and saved files) and milestone M6 (the
> installer, the first-run download, Test my PC and the guide for friends)
> are done (see [Roadmap](#roadmap)). The installer, the first-run download
> and Test my PC pass the release test in a clean Windows Sandbox.

**Installing it on your PC?** The [guide for friends](docs/friends-readme.md)
([中文版](docs/friends-readme.zh-CN.md)) covers the install (the installer is
unsigned, so Windows warns first), the first start, the microphone,
translation keys, Test my PC and saved files, one screen per task.

## What it does

- **Two sources, two streams.** PC audio (captured with WASAPI loopback --
  Windows' way of recording what the PC plays) and one microphone, as two
  independent streams that only listen.
- **Local recognition.** Speech recognition runs on your PC, free and
  streaming. The model is chosen by a PC test on your own hardware.
  Stumbles -- a word said twice, a 呃 or an "um" -- are cleaned out of
  each line (a setting, on by default).
- **Online translation.** Microsoft Translator's free tier by default. Paid AI
  translation -- Claude, or any OpenAI-compatible service (GPT, Grok, DeepSeek,
  a custom one) -- only as a switch you turn on.
- **A floating subtitle window.** Always on top: the original line with its
  translation line beneath, scrolling up. Movable, resizable, themed. Each
  line holds one sentence, and a long one is cut at a comma, so its
  translation comes sooner; switch that off for music.
- **Sessions and saved files.** A session runs from Start to Stop. A
  transcript file (plain text or SRT) and an audio file (MP3) are optional,
  off by default, and go to a save folder you pick.
- **Look up selected text.** Select text in any program and press
  Ctrl+Alt+T: a popup by the mouse pointer shows its translation, through
  the same translator, with or without a session. A history of this run's
  lookups, and a daily lookups file, off by default.
- **In English or Chinese.** The app's own words -- menus, settings,
  notices, the installer -- follow Windows' display language: English,
  Simplified or Traditional Chinese. A setting picks one instead.
- **Easy to share.** A per-user Windows installer that runs without Python.
  Each user enters their own key.

## Design commitments

Privacy and control are part of the specification, and each one becomes a
tested rule during the build:

- **Audio stays on your PC.** Recognition is local. Only finals -- the fixed
  text of each finished sentence -- go to the translator you chose. No cloud
  recognition, no telemetry.
- **A lookup sends only the text you selected,** when you press its hotkey.
  Text that looks private -- a key, a card number, an ID number, a
  password -- waits for your choice, and a part you hide never leaves the
  PC. For 10 minutes after a lookup, the Microsoft connector asks every 60
  s for its language list, without your key and without any text, to keep
  its connection open; an idle app sends nothing.
- **Nothing from speech is saved unless you turn saving on,** and a lookup
  only while Save lookups is on. Logs and crash reports never hold
  subtitle or lookup text.
- **Keys stay in Windows Credential Manager** -- never in config files, logs,
  transcript files or crash reports.
- **Paid translation is opt-in.** When the free quota runs out, translation
  pauses with a notice while the original lines continue. The tool never
  switches to a paid provider by itself.
- **Devices are read-only.** Shared mode only. The tool never changes a sample
  rate, a volume or Windows' default devices.

## Requirements

- Windows 10 22H2 or Windows 11, x64
- An internet connection for translation and the first-run model download
- A Microsoft Translator free-tier key for translation

## Roadmap

| Milestone | Delivers | Status |
|---|---|---|
| M1 | Packaged skeleton: capture of both sources, the engine interface, a one-folder exe | Done (2026-12-09) |
| M2 | PC test: the recognition model chosen on real hardware | Done (2026-12-10) |
| M3 | Live pipeline: two streams, sessions, device changes, echo guard | Done (2026-12-10) |
| M4 | Translation: the Microsoft provider, the Claude and OpenAI-compatible connectors, quota | Done (2026-12-10) |
| M5 | Subtitle window, tray, settings and saved files | Done (2026-12-12) |
| M6 | Release: installer, first-run model download, Test my PC | Done (2026-12-13): the third-party notices, the first-run model download, the installer (no admin rights) and Test my PC (its public test slice published as the release `test-slice-1`) pass the clean-Sandbox release test; the [guide for friends](docs/friends-readme.md) covers the unsigned installer. Released as [v0.1.0](https://github.com/Josh-Chung/realtime-subtitle-tool/releases/tag/v0.1.0) (2026-12-13) |

Left out of version 1 on purpose: karaoke word timing, languages beyond
English and Chinese, auto-update, code signing, macOS and Linux, telling
speakers apart within one source, and a GPU path.

## How this project is built

This project is built by AI coding agents working to a written specification,
with a human owner making the decisions.

- **Entry files** -- [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md) and
  [`GEMINI.md`](GEMINI.md) are byte-identical, one per agent (Claude, Codex,
  Gemini). They hold the product, its boundaries and the workflow.
- **Companion files** -- [`.workflow-references/`](.workflow-references/)
  holds the detailed rules: capture and recognition, translation, subtitle
  output, packaging, visual presentation, git, and the
  [glossary](.workflow-references/glossary.md).
- **Requirements** -- [`docs/requirements.md`](docs/requirements.md) holds
  the product statement and the confirmed Settings Contract (the default
  settings); [`config/defaults.toml`](config/defaults.toml) holds the same
  values as the app loads them.
- **Data flow** -- [`docs/data_flow_diagram.md`](docs/data_flow_diagram.md)
  shows how audio and text move between threads, what may cross the network,
  and the session, device, translation and quota state machines.
- **Licenses** -- [`docs/third-party-licenses.md`](docs/third-party-licenses.md)
  records every library, model and tool with its license, before it is added.
- **Project memory** -- [`MEMORY.md`](MEMORY.md) records facts, decisions
  with the alternatives considered, and lessons learned; what a session
  rarely needs moves to [`MEMORY-archive.md`](MEMORY-archive.md) (decisions
  about one finished area, the milestones' gate evidence) and
  [`MEMORY-archive-errors.md`](MEMORY-archive-errors.md) (errors already
  fixed).

## Development setup

Windows 10 22H2 or Windows 11, x64.

1. Install **Python 3.12 from python.org** and **[uv](https://github.com/astral-sh/uv)**,
   for example with winget: `winget install --id Python.Python.3.12 --exact --scope user`
   and `winget install --id astral-sh.uv --exact`.
2. Create the virtual environment, install the locked, hash-checked
   requirements, and fetch the subtitle typeface (Noto Sans SC, about 17 MB,
   checked against its pins in
   [`fonts.toml`](src/realtime_subtitles/ui/fonts.toml)) and the license
   texts no installed package carries (about 0.6 MB, pinned in
   [`licenses.toml`](packaging/licenses.toml)). The build ships both, but
   git never holds them:

   ```sh
   uv venv -p 3.12 --seed .venv
   uv pip install --python .venv --require-hashes -r requirements.txt -r requirements-dev.txt
   uv pip install --python .venv --no-deps --no-build-isolation -e .
   .venv/Scripts/python packaging/fetch_fonts.py
   .venv/Scripts/python packaging/notices.py
   ```

3. Run the tests and the start-up self-check:

   ```sh
   .venv/Scripts/python -m pytest
   .venv/Scripts/python -m realtime_subtitles.app.selfcheck
   ```

4. Turn on the privacy guard once per clone: `git config core.hooksPath scripts/hooks`.
5. Download the default recognition model (about 615 MB) into the data
   folder's `models/`. The data folder holds models, PC-test recordings and
   test sets: `%LOCALAPPDATA%\RealtimeSubtitles` by default, or the folder in
   the environment variable `RTS_DATA_DIR` (for a larger drive). The file
   names, sizes and SHA-256 pins are in
   [`models.toml`](src/realtime_subtitles/recognition/models.toml); every
   file is checked against its pin, and a cut-off download continues where it
   stopped when run again:

   ```sh
   .venv/Scripts/python -m realtime_subtitles.app.main --download-model
   ```

   The desktop app does the same by itself: opened without its model, it
   shows the download size and fetches the model once you click Download.

6. Decode the test WAV, and capture PC audio and the microphone for 10
   seconds (play something while it runs, or PC audio counts no frames):

   ```sh
   .venv/Scripts/python -m realtime_subtitles.app.main --decode-wav tests/fixtures/zh_en_librivox.wav
   .venv/Scripts/python -m realtime_subtitles.app.main --capture-test 10
   ```

   For the PC test, `--record SECONDS` saves both sources as WAV files in
   the data folder's `pc-test/`, never inside the repository (`--record-dir`
   picks another folder).
   Start speaking when it prints "Recording now" (opening the devices takes
   a few seconds). It reports each file's peak level, flags a nearly silent
   one, and reports any microphone sound lost because the PC was too busy:
   record 5 seconds while speaking first, to check the input channel and the
   gain.

   A live session (milestone M3): `--session SECONDS` listens to both
   sources and prints each subtitle line as it closes, marked `[PC]` or
   `[Mic]`, with any notice such as "Microphone disconnected"; Ctrl+C ends
   it early. Plug or unplug a device while it runs, and it reopens within
   about 2 seconds. At the end it checks that every device's format, volume
   and mute, and Windows' default devices, are as before. `--no-text` prints
   only the notices and counts. Events go to the data folder's `logs/`,
   never with subtitle text.

   Translation (milestone M4): keep a key for each provider you use with
   `--set-key PROVIDER` (`microsoft`, `claude`, `openai`, `xai`,
   `deepseek` or `custom`). It asks for the key with hidden typing and keeps
   it in Windows Credential Manager, never in a file; Enter alone removes
   it. `--translate-test PROVIDER` translates two fixed lines and checks the
   replies. `--session` then prints each line's translation beneath it,
   with Microsoft Translator unless `--translator PROVIDER` picks another;
   `--translation-model` changes the model, Custom also needs `--base-url`,
   and a regional Microsoft resource needs `--region`. Characters and
   tokens sent are counted per provider per month in
   `%APPDATA%\RealtimeSubtitles\usage.json`.

   Selection translation (issue #7): `--read-selection
   SECONDS` waits that long while you select text in another program, then
   reads the selection through UI Automation three times, half a second
   apart, and prints what each attempt found. Nothing is copied, pressed or
   saved. `--check-clipboard-history` checks that the tool can delete its
   own copy from Windows' clipboard history (Win+V): it saves your
   clipboard, copies a marker text, deletes that one history entry, puts
   your clipboard back and compares. It changes the clipboard for a moment,
   and it does not run while the history is full (25 entries), since a new
   copy would push out the oldest unpinned entry.

   The PC test itself (milestone M2) needs the shortlist's model files (each
   with its source and pin in `models.toml`) and the public test slice: put
   ASCEND's test file in the data folder's `test-sets/ascend/`, then run

   ```sh
   .venv/Scripts/python tools/make_ascend_slice.py
   .venv/Scripts/python -m realtime_subtitles.pctest
   ```

   Results are summed up in [docs/pc-test-report.md](docs/pc-test-report.md).

   To time the live pipeline against the performance targets (partial text
   and final lines on screen, an hour with both streams, CPU and memory),
   close the app and run

   ```sh
   .venv/Scripts/python tools/measure_pipeline.py --minutes 60
   ```

   It plays the public test slice through a real session from stand-in
   devices. Translation is off unless you add `--translate`, which uses
   your kept key and counts toward the month's usage; Step 3's delay targets
   are measured with it on, and every translation attempt is kept with how
   long it took and how it ended, so failures can be traced to their kind.
   While it runs, it notes which programs use the CPU, so a stream falling
   behind can be laid against its cause.
   `--line-closing-silence
   0.8` tries another line-closing silence (the silence after speech before a
   line closes), for that run only. Results are in
   [docs/test_report.md](docs/test_report.md); runs against the targets as
   first written are in [docs/performance-report.md](docs/performance-report.md).

7. Run the desktop app (milestone M5): with no command, the subtitle window
   opens with its tray icon. If your data folder is not the default, set
   `RTS_DATA_DIR` first, as in step 5.

   ```sh
   .venv/Scripts/python -m realtime_subtitles.app.main
   ```

   Press **Start** in the window (or Ctrl+Alt+S) to begin a session and
   **Stop** to end it; the **PC** and **Mic** buttons beside them switch each
   source on or off, and are outlined instead of filled while it is off. With the Outline
   only theme, while a session runs, the buttons show while the mouse is over
   the window. Ctrl+Alt+H (or **Show subtitle window** in the tray menu)
   shows or hides the window, and the app starts with it as you left it;
   starting a session shows it. Ctrl+Alt+M turns the
   microphone on or off, even while the window is locked. While a source is
   off, the window says "PC audio off" or "Mic off" at its top right.
   Select text in any program and press Ctrl+Alt+T to see its translation
   in a popup by the mouse pointer, with or without a session (issue #7:
   the [URD](docs/selection-translation.md) and the
   [PRD](docs/selection-translation-prd.md)).
   Text that looks private -- a key, a card number, an ID number, a
   password -- is held back until you choose to hide it, send it or cancel.
   Where a program cannot share its selection (WeChat, Telegram), the popup
   offers to read it by copying, this once or always: the text is on the
   clipboard for a moment, then your clipboard is put back and the copy
   removed from clipboard history. Never in a terminal, VS Code, Kindle
   (which copies only with its own Copy button) or a program run as
   administrator.
   Windows usually keeps no copy in clipboard history; if a copy does
   push the oldest unpinned entry out of a full history (25 entries), the
   popup says so. Settings, General changes both. **Lookups...** in the
   tray menu lists this run's lookups, newest first, each with **Copy**;
   they are kept in memory only, and **Clear** forgets them. **Save lookups**
   (tray menu, or Settings, Saving; off by default) also adds each one to
   `lookups_YYYY-MM-DD.txt` in the save folder: its time, the text and its
   translation, with a private part you hid saved as `[hidden]`.
   Right-click the
   tray icon for the rest: the two sources, **One sentence per line**, **Show subtitle window**, **Lock window** (click-through),
   saving a transcript, MP3 or lookups, **Lookups...**, **Settings...**, **Test my PC** and **Quit**.

   **Test my PC** checks whether this PC keeps up with live subtitles, and
   says what to change. It runs the speech model on a public test slice
   (12 MB, downloaded the first time and checked against its SHA-256 pins),
   on both sources at once as a session would, for 10 minutes; if that is
   too slow it tries 1 thread, then one source, up to 30 minutes in all. A
   different thread count is then one click away. It will not start while
   a session runs. The same test runs in a console:

   ```sh
   .venv/Scripts/python -m realtime_subtitles.app.main --test-my-pc
   ```

   Its result -- numbers only -- is saved in the data folder's `pc-test`
   folder.

8. Build the one-folder app, then run it in a clean Windows Sandbox (turn on
   the Windows Sandbox feature first; it needs Windows Pro or Enterprise):

   ```sh
   .venv/Scripts/pyinstaller --noconfirm --distpath build/dist --workpath build/work packaging/realtime_subtitles.spec
   .venv/Scripts/python packaging/sandbox_gate.py
   ```

   The folder `build/dist/RealtimeSubtitles` holds two programs:
   `RealtimeSubtitles.exe` opens the app with no console window, and
   `RealtimeSubtitles-cli.exe` runs the command-line checks above
   (`--decode-wav` and the rest) in a console; the Sandbox gate runs that one.
   Beside them, `THIRD-PARTY-NOTICES.txt` lists every bundled component and
   downloadable model with its license texts; the build stops if any is
   missing.

9. Build the per-user installer from that folder (needs
   [Inno Setup 7](https://jrsoftware.org/isdl.php)):

   ```sh
   .venv/Scripts/python packaging/make_installer.py
   ```

   It writes `build/installer/RealtimeSubtitles-Setup-<version>.exe`, which
   installs into the user's own Programs folder with no admin rights and adds
   a Start menu entry. Its uninstaller removes the program, the downloaded
   models and Test my PC's test slice, and keeps the save folder, the
   settings and Test my PC's results.

   Then test the installer in a clean Windows Sandbox:

   ```sh
   .venv/Scripts/python packaging/sandbox_gate.py --release
   ```

   It installs silently, downloads the speech model (615 MB; the Sandbox gets
   the network for this run only) and checks every file, decodes the test
   recording with the installed app, runs Test my PC with its shortest runs
   (one pass of the test slice, about 6 minutes each, to keep the gate short)
   and quotes its report, checks that the notices sit beside the programs,
   uninstalls, and checks that the program, the models and the test slice are
   gone while Test my PC's results, a file in the save folder and one in the
   settings folder are still there. The Sandbox's own account is an
   administrator, so the gate starts the installer with those rights removed
   (`runas /trustlevel:0x20000`, Windows' Basic User level), checks from
   inside that it has none, and shows where the installer registered itself:
   under the current user only.

To add a package: record its license in `docs/third-party-licenses.md`
first, add it to `requirements.in` (or `requirements-dev.in`), and recompile
with the command at the top of that file.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Third-party libraries and models keep their own licenses;
each build lists them in `THIRD-PARTY-NOTICES.txt`, beside the app's
programs, made by [`packaging/notices.py`](packaging/notices.py) from
[the license record](docs/third-party-licenses.md).
