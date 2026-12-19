# Proposals for the instruction files (2026-12-18)

**For:** the manager of the instruction files (`CLAUDE.md`, `AGENTS.md`,
`GEMINI.md` and `.workflow-references/`), which agents may not change.
**From:** the builder agent, after three changes Josh confirmed on 2026-12-18.
**Status:** answered 2026-12-19. The manager applied proposals 1-5 and 7 in
their own words (a third hotkey, the window's source switches and their
mark, one left edge for every subtitle line, and the glossary's note on
the English wording); proposal 6, the Interface language row, is a product
detail that `docs/requirements.md` decides, under the entry files' new
"Who Decides What".

Josh confirmed three changes that the instruction files still describe the old
way:

- **Source switches on the window** (GitHub issue #1,
  [URD and PRD](source-switches.md)): PC and Mic buttons beside Start and
  Stop, a third global hotkey for the microphone, and a status mark while a
  source is off.
- **Left-aligned subtitle lines** (GitHub issue #6, merged in `7647511`):
  centered lines moved every word of the sentence still being spoken as it
  grew, so every line now starts on one left edge.
- **A Chinese interface** (GitHub issue #5,
  [URD and PRD](interface-language.md)): the app's own words -- menus,
  settings, notices, Test my PC, the installer -- in Simplified or
  Traditional Chinese, following Windows' display language or a setting.

Each proposal gives what the file says now and the change. The code and the
project's own docs (`docs/requirements.md`, `README.md`, the friends'
guides) already follow all three.

## Summary

| # | Where | Proposal |
|---|---|---|
| 1 | `subtitle-output.md` DI4 | Three global hotkeys: add microphone on/off |
| 2 | `phase-1-discovery.md`, the Settings Contract's Hotkeys row | Add Ctrl+Alt+M |
| 3 | `subtitle-output.md` DI1 | Unlocked, the window also shows the PC and Mic switches |
| 4 | `subtitle-output.md` DI3 | Add "a source switched off" to the status marks |
| 5 | `visual-presentation.md` H3 | Subtitle lines share one left edge, not one center |
| 6 | `phase-1-discovery.md`, the Settings Contract | Add the Interface language row |
| 7 | `glossary.md`, its scope note | The terms and the labels the rules quote are the English wording |

## 1. DI4: a third hotkey

**Now:** "There are two global hotkeys, both configurable: show/hide the
window, and start/stop session."

**Proposed:** "There are three global hotkeys, all configurable: show/hide
the window, start/stop session, and microphone on/off. The microphone
hotkey works while the window is locked or hidden; while no session runs, it
sets the microphone for the next one, as the tray's switch does."

**Why:** a locked window lets every click through, so its buttons cannot
help then. Josh's need (issue #1) is to turn the microphone off right after
he finishes talking, so it stops recognizing the room; a hotkey works in
every window state. The tray menu does not change.

## 2. The Settings Contract's Hotkeys row

**Now:** "Ctrl+Alt+S start/stop session; Ctrl+Alt+H show/hide the window --
checked at registration, and a combination Windows refuses is reported for
the user to replace"

**Proposed:** "Ctrl+Alt+S start/stop session; Ctrl+Alt+H show/hide the
window; Ctrl+Alt+M microphone on/off -- checked at registration, and a
combination Windows refuses is reported for the user to replace"

## 3. DI1: the window's buttons

**Now:** "Unlocked, it is moved by dragging, resized from its edges, and
shows its Start and Stop buttons; locked, it is click-through"

**Proposed:** "Unlocked, it is moved by dragging, resized from its edges,
and shows its Start and Stop buttons and a switch for each source (PC and
Mic); locked, it is click-through"

## 4. DI3: a mark for a source switched off

**Now:** "Status marks -- saving (TF1), recording (AF1), falling behind
(RE7), stopped (SE3), not translated (TR8) -- each carry an icon and a text
label, never color alone."

**Proposed:** "Status marks -- saving (TF1), recording (AF1), a source
switched off (DI4), falling behind (RE7), stopped (SE3), not translated
(TR8) -- each carry an icon and a text label, never color alone. A source
switched off is the user's choice, never shown as stopped, which means a
failure."

## 5. H3: one left edge for subtitle lines

**Now:** "One block gets **one** axis: centered subtitles stay centered,
settings rows stay left-aligned. Every edge sits on the T2 spacing set."

**Proposed:** "One block gets **one** axis: every subtitle line, original
and translation, of both sources, starts on one left edge after the source
marks' column, and settings rows stay left-aligned. Every edge sits on the
T2 spacing set."

**Why:** with centered lines, each new word of the sentence still being
spoken re-centered its line and moved every word before it -- 131 px over
one sentence in the test. Josh chose left alignment at the live check of the
smooth-scrolling fix (issue #6). The rule's purpose, one axis per block, is
kept.

## 6. The Settings Contract: Interface language

**Now:** no row; the interface is English by default only because every
label is written in English.

**Proposed:** a new row after Window:

| Setting | Default | Rule |
|---------|---------|------|
| Interface language | Follow Windows: Simplified Chinese when Windows' display language is a Simplified Chinese one, Traditional Chinese when it is a Traditional one, English otherwise; or English, Simplified or Traditional Chinese chosen in Settings, applied at the next start, with a Restart now button beside it | subtitle-output.md DI1-DI4 (their labels); packaging-and-release.md PK2 (the installer follows the same language) |

**Why:** Josh's friends read Chinese (issue #5). A Windows set to Chinese
says what its user reads, so no question is asked at first start; a
setting covers a PC whose Windows is English. Names, device names, the
subtitle text, logs, the console tools and the marks inside saved files
(TF3) stay as they are.

## 7. The glossary: English wording, Chinese terms

**Now:** "canonical terms for this project. Use these exact terms in code
comments, docs, settings labels, notices and reports."

**Proposed:** "canonical terms for this project. Use these exact terms in
code comments, docs, settings labels, notices and reports. They, and every
label a rule quotes ("REC", "Mic off", "Test my PC"), are the English
interface's wording; a Chinese interface shows the same label in its own
words, and each term's approved Simplified and Traditional wording lives in
`src/realtime_subtitles/wording/terms.toml`, which a test checks against
every catalog."

**Why:** with two more interface languages, a rule that quotes a label
would otherwise read as if only the English text met it. Josh approved the
Chinese terms on 2026-12-18 (for example session: 会话 / 會話; PC audio:
系统音频 / 系統音訊).
