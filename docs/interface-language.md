# Interface language: Simplified and Traditional Chinese

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`) for GitHub issue #5, started
2026-12-18.

## User requirements (URD)

**Status: confirmed by Josh, 2026-12-18.**

### The need

Issue #5: "For now, the app only have English version. Add Chinese
version", with other languages as an alternative. The friends the tool is
for read Chinese; today every menu, button, setting and notice is English,
and `docs/friends-readme.zh-CN.md` has to give each English label with a
Chinese explanation beside it.

What the code has today: about 450 visible strings in 25 files under
`ui/` and `app/`, each written in English where it is used. Qt already
ships Chinese for its own standard parts (`qt_zh_CN.qm`, `qt_zh_TW.qm`),
and its translation tools come with the installed PySide6. The installer
(Inno Setup) is English only.

This is the interface's own language. It is not the recognition or
translation language pair (Settings Contract row 1), which does not change,
so B6's "a language beyond the pair" does not apply.

Josh's choices (2026-12-18): **follow Windows, with a setting**; **a change
applies at the next start, with a Restart now button**; **the subtitle
window's marks and tags and the installer follow the language too**;
**Simplified and Traditional Chinese**; **Josh checks all the wording**.

### Requirements

1. **Three interface languages:** English, 简体中文 (Simplified) and 繁體中文
   (Traditional, with Taiwan's software vocabulary: 軟體, 設定, 影片).
2. **Follow Windows by default.** With Windows' display language Chinese
   (Simplified: China, Singapore; Traditional: Taiwan, Hong Kong, Macao),
   the app starts in that Chinese; with any other language, in English.
3. **A Language setting** in Settings → General: Follow Windows, English,
   简体中文, 繁體中文 -- each language named in its own script, so it can be
   found whatever language the app is showing.
4. **A change applies at the next start.** A notice says so, with a
   **Restart now** button. Restart now ends a running session exactly as
   Stop does -- every line it promised to save is saved -- then closes the
   app and opens it again.
5. **What follows the language:** the tray menu, the subtitle window's
   buttons, its status marks and the PC / Mic tags before each line, every
   Settings page, Test my PC, the model download window, the translator
   switch window, every notice, theme names, and Qt's own standard buttons.
6. **The installer** shows its pages in the language Windows uses, the
   same three.
7. **What stays as it is:** names (Microsoft Translator, Claude, GPT, Grok,
   DeepSeek, model IDs, region names), device names (Windows gives them
   already in its own language), keys, file and folder names, the subtitle
   text itself, logs, the console tools, and the marks inside saved TXT and
   SRT files ([PC], [Mic], "not translated"), whose format TF3 fixes.
8. **One term, one wording.** A shared term list fixes each key term once
   (session, source, partial, final, translation line, transcript, save
   folder, ...) in both scripts, and every string uses it.
9. **Nothing else changes:** behavior, settings, saved files, the window's
   layout rules and the English interface stay as they are.

### Who and where

Josh and the friends who use the tool, on Windows set to Simplified
Chinese, Traditional Chinese or English. The setting serves anyone whose
Windows language is not the one they want to read.

### Success criteria

- On a Windows set to Simplified (or Traditional) Chinese, a first start
  shows every covered window in that script, with no English word left
  except the names in requirement 7.
- Changing the setting and pressing Restart now reopens the app in the new
  language within a few seconds, and a running session's saved files are
  complete.
- No translated label is cut off or overlaps another, in any window.
- Josh has read and approved the term list and every window in both
  scripts.

### Checked by tests in seconds (gate item 5)

- Every English string has a translation in both Chinese catalogs: none
  missing, none left unfinished, and each keeps its placeholders (`{}`).
- The language picked for each Windows display language and each setting
  value follows requirement 2 and 3 (a table test).
- With each Chinese catalog loaded, every covered window, built in a test,
  shows no English word outside an allowed list of names.
- Every key term is worded as the term list says, in both scripts.
- In each language, every label fits its widget (no clipped text).
- Restart now stops a running session through the same path as Stop
  before the app closes.
- The installer script lists the three languages.

### Open points (Claude's defaults; change any at review)

1. **Hong Kong and Macao Windows get Taiwan wording** (default). A separate
   Hong Kong variant would be a third Chinese catalog.
2. **The friends' guides:** `friends-readme.zh-CN.md` is rewritten to use
   the Chinese labels the app now shows (default). A Traditional guide
   (`friends-readme.zh-TW.md`) is not part of this iteration; it can follow
   as its own task.
3. **The subtitle window's few words in Traditional** (marks, tags,
   buttons) are drawn with the bundled font, which is the Simplified
   design: a few characters take mainland shapes. The settings windows use
   Windows' own font, so they look right. The PRD will propose whether to
   bundle a Traditional font too (its size and license first, B5).
4. **The English text does not change,** except where a test finds a
   string built from pieces that cannot be translated as a whole; such a
   string is rewritten as one sentence with a placeholder.

### Out of scope

- Other interface languages (each later as its own small task, when
  someone can check its wording).
- Saved-file marks and the console tools (requirement 7).
- A change to the recognition or translation language pair.

### Rule changes this needs

The instruction files quote English labels ("Saving", "applies from the
next session", "Reset position", ...). With a Chinese interface these are
the English wording of each label; a proposal will say so, and add the
Language row to the Settings Contract, after the PRD is confirmed.

## Product requirements (PRD)

**Status: waiting for Josh's review.**

Path A (build), on `feature/interface-language`.

### The mechanism (decided 2026-12-18)

**A string table in TOML files, looked up by a small Qt-free function.**
Josh chose it after a blind second opinion (a fresh-context reviewer)
picked it and rated the call clear. The builder had first picked gettext.

| Option | Why not |
|---|---|
| Qt's translation system (`tr()`, `.ts`, `.qm`) | Some text is written outside Qt: the core's notices (about 40 strings) and Test my PC, whose report comes from a console program that imports no Qt. Using Qt there would break the recorded Qt-free core |
| Python's `gettext` (`.po`, `.mo`) | Works without Qt too, but adds Babel as a tool, its license row and a compile step: this Python has no `msgfmt.py` |

Qt's own standard parts still use Qt's catalogs: one `QTranslator` loads
`qtbase_zh_CN.qm` or `qtbase_zh_TW.qm` from PySide6's translations folder.
They are part of Qt, already recorded (LGPL-3.0).

### Features

**F1. The lookup** (`infra/wording.py`, Qt-free)

- `t("Start session")` gives the text in the run's language, or the
  English itself when no catalog is loaded, so English stays the default
  everywhere, tests included.
- Placeholders are kept in the catalog text and filled after the lookup:
  `t("{source} stopped: recognition failed", source=...)`. A string with
  two or more placeholders names them, so Chinese can put them in another
  order.
- Text is looked up where it is shown, never when a module loads (about
  57 constants in `ui/` and `app/` move into the code that shows them).
- Sentences built from pieces become whole sentences with placeholders
  (the "applies from the next session" fragment and five others the
  review found), so each can be translated as a whole.

**F2. The catalogs** (`src/realtime_subtitles/wording/`)

- `zh_Hans/` and `zh_Hant/`, each with one TOML file per area -- tray,
  subtitle window, each Settings page, Test my PC, model download,
  translator switch, notices -- one line each: `"Start session" = "开始会话"`.
  About 441 strings, about 40 KB per script in all, so one file per area
  keeps each under 32 KB and lets Josh review one window at a time.
- `terms.toml`: the shared term list, about 40 key terms in both scripts,
  which Josh reviews first, before any other string is drafted.
- The PC / Mic tags: translated where the window shows them; the saved
  files keep `[PC]` and `[Mic]` (TF3). Today one table serves both
  (`SHORT_LABELS`), so the window looks its labels up and the files do not.

**F3. Picking the language** (`app/`, `config/defaults.toml`)

- A new setting, `[interface] language = "follow_windows"`; the other
  values are `en`, `zh_Hans` and `zh_Hant`.
- Follow Windows reads Windows' display language at start (a Windows API
  call, its name and behavior taken from Microsoft's documentation at
  build time, B4) and maps it: `zh-CN`, `zh-SG` and other Simplified
  locales to `zh_Hans`; `zh-TW`, `zh-HK`, `zh-MO` and other Traditional
  locales to `zh_Hant`; anything else to English.
- Test my PC's console program gets the run's language as an argument, so
  its report comes back in the same language.
- Test my PC's window stops reading meaning out of English text: the
  report carries its recommendation and progress as fields of their own
  (today the window matches English lines and a "Recommendation:" prefix).

**F4. The Language setting and Restart now** (Settings → General,
`app/controller.py`, `app/main.py`)

- A Language list: Follow Windows, English, 简体中文, 繁體中文 -- the three
  languages in their own scripts; "Follow Windows" in the current
  language.
- A change is saved at once, and the page says it applies at the next
  start, beside a **Restart now** button.
- Restart now takes the Quit path -- a running session stops exactly as
  Stop does (SE3), the hotkeys and devices are let go, the windows close --
  and only once the app has finished does it start itself again (the
  installed exe, or the same Python command from source). The new copy
  then finds every hotkey free.

**F5. The installer** (`packaging/realtime_subtitles.iss`)

- A `[Languages]` section with English, `ChineseSimplified.isl` and
  `ChineseTraditional.isl`. Both ship in the official Languages folder of
  Inno Setup 7.1.1 (checked 2026-12-18), under the Inno Setup License the
  project already records; the third-party notices name them. Setup picks
  the language Windows uses; the exact directive is taken from Inno
  Setup's documentation at build time (B4).
  *As built:* `LanguageDetectionMethod=uilanguage` (Windows' UI language,
  the same call as the app's Follow Windows) and `ShowLanguageDialog=no`:
  any other Windows language gets English, the first listed, without a
  question, as the app does. Inno excludes Simplified for a Traditional UI
  language, so Hong Kong and Macao get Traditional (Inno Setup 7.1.1's own
  help, read 2026-12-18).
- The installer has no text of its own beyond Inno's standard messages,
  which those files translate.

**F6. No Traditional font** (URD open point 3)

- The subtitle window paints only a few words of its own (buttons, marks,
  tags). A Traditional font would add about 15 MB to the installer for
  them; Settings → Subtitles already lets a reader pick a Windows font. So
  none is added; the few characters in mainland shapes are a known limit.
- *As built:* URD point 3 assumed the settings windows already looked
  right in Traditional. They did not: their font list puts the bundled
  Noto Sans SC first, then Microsoft YaHei UI, both Simplified designs.
  In Traditional they now put Microsoft JhengHei UI first, a Windows 11
  font that needs no download (Microsoft's Windows 11 font list, read
  2026-12-18); English and Simplified keep the list as it was.

**F7. Docs** (Living Documentation)

- `docs/requirements.md`: a new Settings Contract row, Interface language.
- `docs/friends-readme.zh-CN.md`: the Chinese labels the app now shows.
  `README.md` and `docs/friends-readme.md`: the Language setting.
- `docs/third-party-licenses.md` and `packaging/licenses.toml`: the two
  Inno Setup language files and Qt's Chinese catalogs.
- `docs/data_flow_diagram.md`: Test my PC's language argument.
- An instruction-file proposal: the Settings Contract row, and that the
  labels the rules quote are the English wording.

### Affected milestones and rules

- **M5** (window, tray, settings): every label; DI1-DI4's quoted labels
  keep their meaning in each language.
- **M6** (release): PK1 (the catalogs and Qt's two Chinese catalogs in the
  build), PK2 (the installer's languages), PK4 (the notices), PK5 (the
  clean-sandbox gate runs once in each Chinese), PK7 (the Chinese
  friends' guide names the Chinese labels).
- **TF3:** saved-file marks stay English, unchanged.
- **H4, V1:** every label fits its widget in every language; Chinese in
  the settings windows uses Windows' own font.
- **B4:** the Windows API and the Inno Setup directive come from their
  documentation at build time. **B5:** no new library; the Inno Setup
  language files and Qt's catalogs are recorded.
- **PC-test impact: none.** Recognition and its measurements do not
  change; only the words of Test my PC's report do.

### Tests start from

- `tests/infra/test_wording.py` (new): the lookup, the English fallback,
  placeholders filled after the lookup.
- A catalog test: an AST scan finds every `t("...")` in `src/`. Each has a
  line in both scripts, none empty, with the same placeholders, format
  specs included (`{used:,}`, `{until:%Y-%m-%d}`); no line is left that
  no code uses.
- A "no English left" test: each window is built with each Chinese catalog
  loaded, and every text it shows -- labels, buttons, menu items, list
  items, tooltips, titles -- has no English word outside a list of names.
- A term test: an English string that uses a key term has that term's
  Chinese in its translation.
- A fit test: every label and button is wide enough for its text in each
  language.
- A table test for the language picked from each Windows language and
  setting.
- `tests/app/test_controller.py`: Restart now stops a running session
  through Stop's path before the app finishes, then asks to start again.
- `tests/packaging/`: the installer script lists the three languages; the
  build bundles the catalogs and Qt's two Chinese catalogs.
- Every existing test keeps running in English.
- Each new test is seen to fail before its code is written.

### How the wording is checked

1. Claude drafts `terms.toml`; **Josh reviews it** before anything else is
   drafted.
2. Claude drafts each area's catalogs in both scripts from it.
3. Josh runs the app in 简体中文, then 繁體中文, and reviews each window;
   changes go back into the catalogs.
4. Nothing is merged before Josh approves both scripts.
