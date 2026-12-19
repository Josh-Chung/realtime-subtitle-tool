# MEMORY.md - Project Memory

> **Scope:** Persistent per-project memory for the agent building and
> maintaining the realtime subtitle tool. Read at session start, written per
> the Write Rules below. Ships with empty tables, except five starter
> Operational Rules. With its archives, `MEMORY-archive.md` and
> `MEMORY-archive-errors.md`, the **only** workflow files agents modify on
> their own initiative -- all others are read-only.

> **Encoding:** structure in English; entries in the project's working
> language. UTF-8-safe edits only (BD-5), prefer targeted edits, inspect the
> diff after every edit. No emoji.

---

## Memory Architecture

**Strategy:** Hybrid (session-level awareness + cross-session persistence)
**Categories:** Project Memory, Decision Memory, Error Memory, Operational
Rules
**Anti-duplication:** `MEMORY.md` = facts, decisions, lessons, rules. Git
history = file-level changes. `docs/` = requirements, PRD, data flow diagram,
PC test report, test report. `config/defaults.toml` = the Settings Contract
values. `MEMORY-archive.md` = area-specific decisions, finished milestones'
gate evidence and older Cleanup Log lines; `MEMORY-archive-errors.md` =
Error rows once fixed.
One home per item -- link, do not copy.

---

## Project Memory

*Fundamental facts (identity, stack, constraints, environment). Permanent;
corrected in place.*

| Key | Value | Last Updated | Updated By |
|---|---|---|---|
| Repository | Public on GitHub: https://github.com/Josh-Chung/realtime-subtitle-tool (remote `origin`, default branch `main`); GitHub secret scanning and push protection on | 2026-12-09 | User + Claude |
| Commit identity | This repo commits as `Josh-Chung` with the GitHub noreply address (repo-local `user.email`); the global git email is never used here | 2026-12-09 | Claude |
| Privacy guard | `scripts/hooks/pre-commit`, turned on per clone with `git config core.hooksPath scripts/hooks`; extra private strings go in the untracked `.git/info/private-patterns` | 2026-12-09 | Claude |
| Dev PC | Windows 11 Pro (build 26300), Intel Core i7-8550U with 8 logical cores (the spec's design target), 15.9 GB RAM, about 12.9 GB free on C: after the Step 1 installs (15 GB before) | 2026-12-09 | Claude |
| Python | python.org 3.12.10 installed per-user (winget `Python.Python.3.12`) and used by `.venv`; 3.11.5 stays the default `python` (3.7 also present); the `py` launcher now defaults to 3.12 | 2026-12-09 | Claude |
| Build tools | uv 0.13.13, the project's own copy (winget `astral-sh.uv`, in `%LOCALAPPDATA%\Microsoft\WinGet\Links`); an older uv 0.5.29 inside Goose may come first on PATH, so check `uv --version`. Windows Sandbox turned on by Josh on 2026-12-09 (no `wsb` command on this build; the gate starts `WindowsSandbox.exe <file>.wsb`); ffmpeg 8.0.1 (gyan.dev full build, GPL) is on PATH, used as a tool only; Inno Setup 7.1.1 installed per-user by Josh on 2026-12-12 (`ISCC.exe` in `%LOCALAPPDATA%\Programs\Inno Setup 7`, not on PATH) | 2026-12-12 | Claude |
| Network | This PC reaches the internet through a local proxy client: Windows' proxy is `127.0.0.1:7897`, and names resolve to fake `198.18.x.x` addresses (TUN mode); the translators' HTTP clients use that proxy. A fresh connection to Microsoft Translator took 1.7-7 s (once over the 5 s connect limit: ConnectTimeout), later requests 0.3-2 s; xAI answered in 2.6-4.7 s, DeepSeek in 0.5-1.3 s. It drops some TLS handshakes (2 of 6 requests to Hugging Face on 2026-12-12: `SSLEOFError`), so network code retries | 2026-12-12 | Claude |
| Milestone status | All six milestones passed and merged: M1 2026-12-09; M2 2026-12-10 `353a1a2` (X-ASR, [report](docs/pc-test-report.md)); M3 2026-12-10 `d4f5686`; M4 2026-12-10 `825f4ad` (Claude BLOCKED: Josh, don't use Anthropic for now; OpenAI BLOCKED: no key); M5 2026-12-12 `272e0aa`; M6 `53dffcb`, v0.1.0 released 2026-12-13. Each gate's evidence: the archive. A microphone left on Windows' default follows Windows when unplugged; "Microphone disconnected" needs one chosen by name. Step 3 2026-12-13 ([report](docs/performance-report.md)): finals miss, accepted (Decision Memory); with translation on (the default), partials 85% within 1 s (92% off) and translations 67% within 2.5 s, both open; endurance, CPU and memory pass. The targets were restated the same day (RE8, `2ae8ccf`); re-measured with translation off ([test report](docs/test_report.md)): partials 71% of words within 1 s and final lines 84% within 2.2 s, both open; the translation line passes, 92% within 1.5 s with Microsoft (2026-12-14, 6,775 characters). 2026-12-14: Josh adopted the comma cut at 30 and kept the 1.2 s silence (Decision Memory); the instructions manager answered [docs/instruction-file-proposals-2026-12-14.md](docs/instruction-file-proposals-2026-12-14.md) the same day (`21c1a58`): RE8 holds the comma cut, Step 3 judges words within 1.2 s and each final line against the limit of what closed it, with translation on, and TR7 counts 600 finals an hour per source on; the code and the timing tool follow (`feature/restated-step3-rules`). Against those targets, with translation on (2026-12-14, 10 min, Microsoft, 6,768 characters; 87,381 this month): partials 99.7% within 1.2 s, final lines 98% within their own limits, translations 98% within 1.5 s, load passes -- Step 3 passes all but endurance, not run; the 40 fallback's 4 lines miss 2.5 s by nature. Endurance (60 min, morning, 39,858 characters; 127,239 this month): passes, and so do partials, finals and load, but translation fails -- 83% within 1.5 s, 34 of 1,363 lines not translated; the cause is unknown because the timing tool did not start the app's log, where the translator records each give-up's error kind. Since `feature/translation-failure-record` the tool starts that log and keeps every attempt (time, duration, the connector's code) with the translation line for each ten minutes; the rerun (14:00, 40,882 characters; 168,121 this month) lost no line, but translation failed again at 85% within 1.5 s: the cause is httpx2's 5.0 s keep-alive default -- after 5 s idle the next request opens a new connection to Microsoft, 1.5-2 s in the daytime, against 0.27 s on an open one ([test report](docs/test_report.md)). Fixed on `fix/translation-keep-alive` (`697ab55`): the Microsoft connector keeps idle connections 120 s; a 10-minute daytime run (16:00, 6,772 characters; 174,893 this month) passed every delay target, translation 98% within 1.5 s -- Step 3 now passes in full (endurance in both 60-minute runs). RE8's follow-ups on `fix/sentence-lines-and-m3-tests` (2026-12-13): a reworded final skips words, piece starts follow RE8, three M3 gate tests added, X-ASR punctuates as it streams (41 of 69 lines close early), glossary and TR7 wording | 2026-12-13 | Claude |
| Feature iterations waiting (PHASE 1, each its own task) | (1) An audio quality option, "maybe later" (Josh, 2026-12-11): speech quality (AF2) dulls music; a music choice (e.g. 48 kHz stereo, 128 kbps, about 58 MB an hour) needs a full-rate copy of PC audio. (2) Slow Microsoft replies: closed by Josh on 2026-12-18 -- since the keep-alive fix (`697ab55`) 98% of translations arrive within 1.5 s, so neither idea (a backup request after about 1.5 s; one request for lines that close together) is needed. Other ideas wait as GitHub issues | 2026-12-18 | Josh + Claude |
| Data folder | `E:\RealtimeSubtitles` (Josh's 5.5 TB "Elements SE" drive, likely USB), set by the user environment variable `RTS_DATA_DIR` on 2026-12-09; holds `models/`, `pc-test/` (recordings, reading script) and `test-sets/`. The dev tools and the real-model tests need E: connected; a shell started before the variable was set must export it | 2026-12-09 | Claude |
| Audio devices | Windows default for recording and playback: Focusrite USB Audio. Recording endpoint "Analogue 1 + 2": 2 channels (Input 1, Input 2), 48 kHz, 24-bit. Also present: Realtek mic array (2 ch) and Intel display audio (playback, default for calls). Documents is local, not synced by OneDrive | 2026-12-09 | Claude |

## Decision Memory

*Confirmed decisions + rationale. Permanent; reversed = marked Superseded.*

Area-specific decisions, once built and tested, live verbatim in
[`MEMORY-archive.md`](MEMORY-archive.md); grep it before changing their area:

| Area | Archived decisions |
|---|---|
| Recognition and the PC test | M1 model and test WAV; M2 shortlist and test set; the reading script as reference text; PC-test code in the app package; Test my PC measures accuracy; recognition threads (Settings row 18) |
| Capture and devices | Core Audio access through comtypes |
| Lines | Repeated-word cleanup; one sentence per line; echo guard similarity 0.6 |
| Translation | Scheduling (3 workers, 10 s limit); free-quota pause; direction-rule tie; paid-translator prompt |
| Window and themes | M5 visual direction (Cinema Ink); M5 visual review; the arrow pointer and hover feedback (#3); source switches on the window (#1); left-aligned lines (#6); a narrow window's marks move below the buttons (#8) |
| Interface language | The Chinese key terms (#5) |
| Saved files | MP3 encoder (lameenc) |
| Packaging | Noto Sans SC kept out of git; two programs; third-party notices |

| Decision | Rationale | Alternatives Considered | Date | Agent | Status |
|---|---|---|---|---|---|
| Track the entry files, companion files and `MEMORY.md` in git | User choice: they get history, backup and sync across devices, and show publicly how the project is built | Ignore them (`GIT_WORKFLOW.md` A.2.1 default) | 2026-12-09 | Claude | Active |
| Default branch `main` | User preference | `master` (git's default on this PC; `init.defaultBranch` unset) | 2026-12-09 | Claude | Active |
| Publish the repository as open source on GitHub, with private data kept out of every tracked file and every commit | User request | A private repository | 2026-12-09 | Claude | Active |
| License: MIT, copyright holder `Josh-Chung` | Shortest and best-known; no planned dependency constrains the app's own license (a blind second opinion checked each one on 2026-12-09 and also picked MIT, rated close). The LGPL duties of PySide6/Qt and the MP3 encoder apply whatever the license (PK4). Watch: one GPL-only Qt module would force GPL-3.0 -- check each module's license before importing it (B5) | Apache-2.0 (runner-up: explicit patent grant, matches sherpa-onnx and others), MPL-2.0, GPL-3.0-or-later | 2026-12-09 | Claude | Active |
| Settings Contract confirmed: every default as listed in `docs/requirements.md`, microphone on Input 1 (values in `config/defaults.toml`) | User review after the start-up self-checks | Changing individual rows (offered row by row) | 2026-12-09 | Claude | Active |
| Concurrency: threads in one process; capture reads without PyAudioWPatch callbacks (M1 refinement: `CaptureStream.read_ready` reads only frames already available and polls every 10 ms, because WASAPI loopback delivers nothing while nothing plays and a waiting read could hang) | sherpa-onnx releases the GIL in decode calls and PyAudioWPatch in reads (source checked 2026-12-09), so both streams run in parallel without two copies of the runtime and model. Flip: if a device change (CA5) needs a PortAudio restart that interrupts the healthy stream for more than about 2 s, move only capture into a helper process. Measured 2026-12-09: a full PortAudio restart silences the microphone 0.68-0.81 s, so D1 holds; re-measured 2026-12-10 at M3 start, close to the microphone's first new frames: 0.08-0.11 s over 5 runs. The plug-in check stays at M3 | One process per stream; an asyncio core | 2026-12-09 | Claude (blind second opinion agreed, clear) | Active |
| Large data (models, PC-test files, test sets) lives in one data folder: `%LOCALAPPDATA%\RealtimeSubtitles` by default, or `RTS_DATA_DIR`; on Josh's PC that is E: | C: had about 15 GB free; the variable keeps the public repo free of drive names, and friends' PCs keep the default | Only PC-test data on E:; only the recordings and script on E: | 2026-12-09 | Josh | Active |
| Both streams share one loaded X-ASR model, each with its own sherpa-onnx stream state and thread -- a deviation from CA1's "its own recognizer" | Gate run (2026-12-10): two copies peaked at 1,537 MB, the whole app's 1.5 GB limit before the window and translator exist; shared 914 MB with identical text and lower RTF, CPU and lag. A blind Opus second opinion picked shared, rated clear, from sherpa-onnx's source; a stress test in `tests/recognition/test_candidates.py` decodes on two threads at once. Costs: one endpoint setting for both streams, switching a stream off frees no memory, a backlog on one stream slows the other | Two separate models; self-quantized int8 X-ASR (loses the publisher's pin); SenseVoice as default | 2026-12-10 | Josh | Active |
| Model: `x-asr-zh-en-480ms` (X-ASR-zh-en, streaming, 480 ms chunks), the default, kept by RE4's rule on this PC ([report](docs/pc-test-report.md)) | Lowest mixed error rate of the candidates passing the speed bar, on both the public slice and Josh's speech | SenseVoice-Small with Silero VAD (phrase by phrase); the bilingual Zipformer 2023-02-20 with CT-Transformer punctuation | 2026-12-10 | Josh | Active |
| Python 3.12 from python.org, per-user; uv (its own copy) locks hashed requirements with `python-preference = only-system` | The standard Windows build carries the least packaging risk with PyInstaller; uv gives one tool for the venv and the hashed lock, and the lock stays installable with plain pip | uv-managed Python (python-build-standalone; the close runner-up); pip-tools; Poetry | 2026-12-09 | Claude (user chose the interpreter source) | Active |
| A Qt-free core plus a thin Qt adapter (a GUI-thread QTimer drains a queue and emits signals) | Most milestone gates are headless pytest checks; the M1 sandbox exe and Test my PC reuse the core without a window | Core objects as QObjects using signals directly | 2026-12-09 | Claude (blind second opinion agreed, clear) | Active |
| Qt comes from `PySide6-Essentials` only (Core, GUI, Widgets), never the `PySide6` bundle | Qt states some add-on modules are GPL-only, which would force GPL on the app; the window, tray and settings need only Essentials; about 170 MB less to download (`docs/third-party-licenses.md`) | The full `PySide6` bundle (Addons, WebEngine, Pdf) | 2026-12-09 | Claude | Active |
| Line-closing silence stays at sherpa-onnx's default 1.2 s (rule 2; set by the app itself since 2026-12-13, next row), and Step 3's final-line target (within 1.0 s of the pause) is accepted as missed: 57% within 1 s over an hour, 90th percentile 2.02 s ([report](docs/performance-report.md)). Its conflict with RE2 and the glossary goes to the instruction files' manager (the report's last section) | Measured 2026-12-13, 10 min each, same audio: 0.8/1.0/1.2 s gave 26/35/49% within 1 s, as fewer lines ended at a sentence end (29/45/57%); accuracy, partials and load unchanged. No value meets 1.0 s: sentence-end lines sit near a partial's 0.8 s delay, pause-closed ones 0.74-0.85 s above the setting. A real-model test fails if a sherpa-onnx upgrade changes the 1.2 s default. Re-tested 2026-12-14 against the restated target (10 min each, [test report](docs/test_report.md)): 1.0 s brought lines a median 0.10 s sooner while lines ending at a sentence end fell from 57% to 45%; 1.1 s sat between; Josh kept 1.2 s | 0.8 s and 1.0 s (measured, worse); a longer silence (not measured); a faster model or smaller chunks (RE4; RE2 rules out chunks under 480 ms) | 2026-12-13, kept again 2026-12-14 | Josh | Active |
| Settings Contract rows 9, 17 and 19 (Josh, 2026-12-13): row 19, line-closing silence 1.2 s, is `[recognition] line_closing_silence` in `config/defaults.toml`, and the app, Test my PC and the timing tool pass it to the model at each load; not in Settings. Row 9 notes the 0.6 echo tuning was done with one sentence per line on; row 17 points to row 19 | RE4 (2ae8ccf) asks the app to set the number itself, so a library update cannot change it | Keep relying on sherpa-onnx's default (what RE4 replaced); a Settings control (no use case: 0.8 and 1.0 s measured worse) | 2026-12-13 | Josh | Active |
| A comma cuts its sentence at once when the part before it is wider than 30 (`EARLY_COMMA` in `sentence_lines.py`), with RE8's 40 rule kept as the fallback; Settings Contract row 17 says so. RE8 says so since 2026-12-14 (`21c1a58`, from [the proposals](docs/instruction-file-proposals-2026-12-14.md), section 1) | Measured 10 min, same audio ([test report](docs/test_report.md)): comma lines' median from the last word 3.73 s to 2.19 s, 10% to 54% within 2.2 s; all final lines 84% to 85%; 3 more cuts in 10 minutes. Josh: a piece wider than 30 is a whole clause, so its translation is no worse | A width limit of 30 (moves only the fallback); a cut at every comma (splits short sentences); closing a line at a short pause before its end mark (not measured); a shorter line-closing silence (measured: little sooner, more half sentences) | 2026-12-14 | Josh | Active |
| Interface language (issue #5, [URD and PRD](docs/interface-language.md)): English, 简体中文 and 繁體中文 (Taiwan vocabulary); follows Windows' display language, with a Language setting; a change applies at the next start, with Restart now; the window's marks and tags and the installer follow it; saved-file marks and console tools stay English. Mechanism: TOML catalogs keyed by the English text and a Qt-free `t()` (`infra/wording.py`); Qt's own `qtbase_zh_*.qm` through one `QTranslator`; no Traditional font | Josh, 2026-12-18: the friends read Chinese. Some text is written outside Qt (the core's notices; Test my PC's console program), so Qt's `tr()` would break the Qt-free core; gettext needs Babel and a compile step here. A blind reviewer picked the TOML table (clear); the builder first picked gettext | Qt `tr()` + `.qm`; gettext `.po`; a setting only or Windows only; switching at once without restart; Simplified only; a bundled Traditional font (about 15 MB) | 2026-12-18 | Josh | Active |
| Selection translation (issue #7, [URD and PRD](docs/selection-translation.md)): select text and press Ctrl+Alt+T; a popup by the mouse shows its translation, through the subtitles' translator and quota; a history window (memory only) and an opt-in daily lookups file; a local privacy check that stops and asks (hide the private parts, send anyway, cancel); a tray switch hides the subtitle window, remembered. The selection is read through UI Automation first; reading by copying only after the user's yes, asked once, default No, and the copy's entry is then deleted from Windows' clipboard history (WinRT bindings, MIT). One app-wide usage counter. The build's probe (2026-12-19): Discord answers from the second ask (so no Text pattern is asked again twice, 0.25 s apart), WeChat and Telegram never (they need copying). Key terms (Josh, 2026-12-19, in `wording/terms.toml`): 划词 / 劃詞, 敏感信息 / 敏感資訊, 通过复制读取 / 透過複製讀取. OCR next; read-aloud later; the rename is its own decision. Keep-warm (Josh's choice B, 2026-12-19): for 10 minutes after each lookup, Microsoft's connector sends a `GET /languages` with no key and no text every 60 s, as a new connection cost 1.7 s through his proxy and an open one 0.2-0.4 s. VS Code answers "nothing selected" with text selected (its screen reader mode is off); F1 never copies there (its terminal takes Ctrl+C as "stop"), so it waits for OCR. A full clipboard history (25) loses its oldest unpinned entry with each copy (Josh's choice B, 2026-12-19): the offer warns, and the popup tells after each copy that pushed one out (entry IDs compared, never their contents), with Don't tell me again | Josh, 2026-12-19: written text matters as much as speech. Copying runs before the privacy check, and Win+V history (on, on Josh's PC) and clipboard watchers keep what another program copies; Josh kept No as the default because watchers can read it at once. Claude first picked automatic copying; a blind reviewer picked asking first (clear) | Copying automatically (the Pot translator's way); UI Automation only (Typora and 哔哩哔哩, both Electron, gave no Text pattern); a panel in the subtitle window; saving inside the transcript; OCR first; for the connection, always warm or no change; for a full history, warning in the offer only, or never copying into one | 2026-12-19 | Josh | Active |
| #7's copy offer asks every time while the setting is Ask first: Read it by copying copies this once, Always read it by copying sets Yes, Don't copy changes nothing ([PRD](docs/selection-translation.md) open point 1) | Josh, 2026-12-19, after his first live try | Asked once in total, the answer kept (the PRD's first default) | 2026-12-19 | Josh | Active |
| `MEMORY.md` keeps what any session could break without knowing: cross-cutting decisions (repository, license, stack, architecture, model, process), current facts and every rule. Area-specific decisions, once built and tested, and finished milestones' gate evidence move verbatim to `MEMORY-archive.md`, listed by area above | Josh, 2026-12-13: archive more at once, so it is needed less often; the file had passed 32 KB with every row protected | Move only the two decisions whose own docs hold them; raise the ceiling (an instruction-file change) | 2026-12-13 | Josh | Active |
| Fixed Error rows are archived in `MEMORY-archive-errors.md`, apart from `MEMORY-archive.md`'s decisions, gate evidence and old log lines | Josh asked for the split, 2026-12-19, the archive near 32 KB; BD-4 splits files by responsibility | Volumes by date, each table spread over files | 2026-12-19 | Claude | Active |
| Product details -- settings and defaults, hotkeys, menus, labels, layout, file formats, tuned values, which features exist -- are decided in this project directory (`docs/requirements.md`, each feature's URD and PRD, Decision Memory), not in the instruction files; no proposal for a detail (the entry files' "Who Decides What", `dfd75d7`) | Josh, 2026-12-19: "The instruction will not talk about the details any more. The details are going to decisions in this project directory." | A proposal to the manager for each detail (the way until 2026-12-19) | 2026-12-19 | Josh | Active |

## Error Memory

*Failures, dead ends, invalidated information (a model name that changed, a
preset URL that moved, a device that refused shared mode). Permanent while
active; once `Promoted` or `Resolved`, moved verbatim to
[`MEMORY-archive-errors.md`](MEMORY-archive-errors.md) -- search it before work
where a past failure may matter.*

| Error | Context | Root Cause | Resolution | Date | Agent | Status |
|---|---|---|---|---|---|---|
| A stub-server test of connection reuse saw a new connection per request | `fix/translation-keep-alive`: the stub answered in HTTP/1.1, yet every reply said `Connection: close` | This PC has a proxy set in Windows; `httpx2` (trust_env) reads it from the registry and sends even 127.0.0.1 requests through it, and the proxy closes them. The real Microsoft requests go through it too | A stub test that depends on connections sets `NO_PROXY=127.0.0.1` (monkeypatch). Other stub tests pass through the proxy unharmed | 2026-12-14 | Claude | Active |
| A test cannot put a button under the mouse once a style sheet gives it a `:hover` rule | `fix/subtitle-button-feedback` (2026-12-18), PySide6 6.12.1: setting `WA_UnderMouse`, sending Enter, HoverEnter or HoverMove events, and `QTest.mouseMove(window.windowHandle(), ...)` all left `State_MouseOver` off; without the `:hover` rule `WA_UnderMouse` alone sets it | Inside Qt's style-sheet engine (Qt's `QStyleOption::initFrom` reads only `underMouse()`); not traced further | Test the rule by painting the button through its style with `State_MouseOver` added to its option (`test_an_enabled_button_deepens_one_step...` in `tests/ui/test_subtitle_window.py`); check the live window with a real mouse by hand | 2026-12-18 | Claude | Active |

## Operational Specification Rules

*Durable rules governing agent behavior across sessions. Permanent; corrected
in place. Agents' writable home for rules (instruction files are read-only).*

**Rule maintenance:** at the first session, replace the placeholder "(at
first session)" in the Added column with that date. Update immediately when a
rule is declared, identified, or corrected. Include a brief *Why* when not
self-evident. Conflicts with instruction files: surface to the user.

| # | Rule | Why | Added | Status |
|---|------|-----|-------|--------|
| 1 | UTF-8-safe editing with post-edit diff inspection | Prevents encoding corruption; saved files carry Chinese text | 2026-12-09 | Active |
| 2 | No emoji in logs, notices or saved files | Terminals, log readers and SRT players render them unreliably | 2026-12-09 | Active |
| 3 | Follow `.workflow-references/GIT_WORKFLOW.md` for all git operations | One source of truth for branching, commits and merges | 2026-12-09 | Active |
| 4 | Never report PASS for a test that did not run to completion | Strict pass reporting prevents false confidence | 2026-12-09 | Active |
| 5 | A model ID, base URL or price written into code or docs carries its source and date | Providers rename models and move prices; an undated value misleads (entry file B4) | 2026-12-09 | Active |
| 6 | The repository is public: no tracked file or commit holds a key, an email address other than the GitHub noreply address, a real name beyond the GitHub handle `Josh-Chung`, a local path containing the Windows user name, PC-test recordings or their reference text (kept in the data folder's `pc-test/`, outside the repository; `private/` stays gitignored for any stray copy), or saved session files | The user open-sourced the repo and asked to keep private info secure; enforced by `.gitignore` and `scripts/hooks/pre-commit` (turn on per clone) | 2026-12-09 | Active |
| 7 | Commit messages end with the `Co-Authored-By` line only -- never a `Claude-Session` link | The repo is public, and the link points to the user's private conversation (user choice) | 2026-12-09 | Active |
| 8 | `llms.txt` (format: llmstxt.org v2.1, checked 2026-12-09) lists every doc in the repo (`AGENTS.md` and `GEMINI.md` are covered by the `CLAUDE.md` entry only while byte-identical to it); a commit that adds, moves, renames or removes a doc, or changes the project status, updates it in the same commit | An index that names a missing file or a stale status misleads AI readers (Living Documentation) | 2026-12-09 | Active |
| 9 | In commands sent through the agent's Bash tool, a doubled backslash can reach the program as a single one, even inside a quoted heredoc; build a literal backslash with `printf '%s' '\'`, and keep regexes free of escaped backslashes (use `\S`-style classes instead) | It silently emptied a privacy-guard probe and broke a regex on 2026-12-09; both looked like passing or failing for the wrong reason | 2026-12-09 | Active |
| 10 | Generated lock files (`requirements.txt`, `requirements-dev.txt`) are exempt from the BD-4 32 KB ceiling: never split them and do not flag them | uv writes them, nobody edits them by hand, and `pip install --require-hashes -r` needs each as one file; `requirements.txt` reached 36.9 KB with the M4 packages (user choice, 2026-12-10) | 2026-12-10 | Active |
| 11 | Run tests that decode with the real model only while the app is stopped, or with Josh's OK | They share the CPU with a live session, which then falls behind (twice on 2026-12-12) | 2026-12-12 | Active |
| 12 | Never move Josh's real mouse pointer without his OK: no `QTest.mouseMove(widget, ...)` or `QCursor.setPos` in tests or probes; simulate with events, or ask him to check by hand | On Windows `QTest.mouseMove` with a widget moves the real pointer; a probe did so on 2026-12-18 while Josh was at the PC | 2026-12-18 | Active |
| 13 | A Python script that writes a repo file passes `newline="\n"` (`write_text(..., encoding="utf-8", newline="\n")`) | On Windows, Python otherwise writes every line ending as CRLF; `core.autocrlf=input` stores LF in the commit but leaves the working copy changed throughout (found 2026-12-18 on `MEMORY.md` and `llms.txt`) | 2026-12-18 | Active |
| 14 | Check the installer script by compiling with `--output-dir=` a folder under `.tmp/` (with `--no-compression`), never into `build/installer` | Inno Setup's compiler deletes the previous installer in its output folder when it starts, even with output off (`/O-`); on 2026-12-18 that deleted the local v0.1.0 installer (restored from the release; archived Error row) | 2026-12-18 | Active |
| 15 | A Bash command that runs tests and then stages or commits starts with `set -o pipefail`, so a pipe to `tail` or `grep` cannot hide pytest's exit code | On 2026-12-18 a test path that did not exist printed "no tests ran" (pytest exit 4), and `pytest ... | tail -1 && git add ...` staged the files anyway: `tail` succeeded | 2026-12-18 | Active |
| 16 | A `fix/` branch made while the app runs from this folder is built in a `git worktree` under the scratchpad: tests there run with `PYTHONPATH=<worktree>/src` and need the ignored `ui/fonts` copied in; then `git worktree remove` | The venv's editable install points at this folder's `src`, and switching branches here changes code under the running app (2026-12-19) | 2026-12-19 | Active |

---

## Write Rules

| Memory Type | Who Writes | Trigger (bound to the workflow) | Must Include |
|---|---|---|---|
| Project Memory | Human + agents | A fundamental fact is established or changes: Settings Contract or PRD confirmation, a scope-altering "Sync Docs" event, an environment fact (Python version, the PC's CPU, the devices in use, the chosen model) | Key, value, date, who established it |
| Decision Memory | Agents | Immediately after the user confirms a significant decision: Settings Contract, stack selection, the PC test's model choice, a provider or preset change, scope pivots, architecture changes | Rationale and alternatives considered |
| Error Memory | Agents | Immediately when a failure, dead end, or invalidated piece of information is confirmed: Step 4 root causes, QA findings, external facts that proved wrong | Root cause and resolution (or `Status: Open`) |
| Operational Rules | Human + agents | Immediately when the user declares a durable rule, an agent identifies one needed for future sessions, or an existing rule proves wrong or incomplete | The rule statement and a brief *Why* |

**Write discipline:**
- Write before "done" -- a task is incomplete until its memory row exists.
- One row per item, updated in place (never duplicate rows).
- Only decisions costly to re-derive; routine choices belong in commit
  messages.
- No transient content (session details, code diffs, progress notes, PC test
  numbers -- those live in `docs/pc-test-report.md`).
- **Status values:** Decision: `Active` / `Superseded by <date> <decision>`.
  Error: `Open` / `Resolved` / `Promoted (<where>)` (= a structural guard
  exists).

---

## Memory Cleanup Policy

Cleanup = condensing or marking, almost never deleting.

**Triggers:**
1. **Handoff (PHASE 2 Step 6):** mandatory consolidation
2. **Size ceilings:** rows -- Project 30, Decision 50, Error 30; bytes -- any
   table cell over 2 KB, or the file over 32 KB. Check both: a single 40 KB
   cell is one row on one line, so row counts report it as compliant
3. **Manual:** the user issues `MEMORY CLEANUP`
4. **Archive:** final pass, then freeze

**Per-category:** Project -- merge duplicates, keep newest, never delete.
Decision -- reversed = `Superseded`, chains of 3+ condensed to final; an
area-specific one, once built and tested, moves verbatim to the archive and
joins the area list. Error --
prevented = `Promoted (<where>)`; it and `Resolved` rows move verbatim to
`MEMORY-archive-errors.md`, on top of its table. An archive file nearing
32 KB is split by responsibility (BD-4), with Josh's OK. Rules -- update in
place, remove only on user instruction. Cleanup Log -- at each pass, the
earlier lines move to the archive's log, at its bottom.

**Protected (never touch):** `Active` decisions (moved verbatim, never
changed), `Open` errors, non-retired rules, rows referenced by open tasks,
the PRD or the Settings Contract.

**Audit:** one line per cleanup pass in the Cleanup Log. Targeted edits only.

---

## Cleanup Log

| Date | Action |
|---|---|
| 2026-12-19 | Size ceiling (the file past 32 KB with a new Open Error row): the lookup history row, prevented by a test, marked Promoted and moved to `MEMORY-archive-errors.md`; the earlier log line to the archive |
