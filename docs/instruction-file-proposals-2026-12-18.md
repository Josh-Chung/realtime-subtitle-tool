# Proposals for the instruction files (2026-12-18)

**For:** the manager of the instruction files (`CLAUDE.md`, `AGENTS.md`,
`GEMINI.md` and `.workflow-references/`), which agents may not change.
**From:** the builder agent, after two changes Josh confirmed on 2026-12-18.
**Status:** waiting for the manager.

Josh confirmed two changes that the instruction files still describe the old
way:

- **Source switches on the window** (GitHub issue #1,
  [URD and PRD](source-switches.md)): PC and Mic buttons beside Start and
  Stop, a third global hotkey for the microphone, and a status mark while a
  source is off.
- **Left-aligned subtitle lines** (GitHub issue #6, merged in `7647511`):
  centered lines moved every word of the sentence still being spoken as it
  grew, so every line now starts on one left edge.

Each proposal gives what the file says now and the change. The code and the
project's own docs (`docs/requirements.md`, `README.md`, the friends'
guides) already follow both.

## Summary

| # | Where | Proposal |
|---|---|---|
| 1 | `subtitle-output.md` DI4 | Three global hotkeys: add microphone on/off |
| 2 | `phase-1-discovery.md`, the Settings Contract's Hotkeys row | Add Ctrl+Alt+M |
| 3 | `subtitle-output.md` DI1 | Unlocked, the window also shows the PC and Mic switches |
| 4 | `subtitle-output.md` DI3 | Add "a source switched off" to the status marks |
| 5 | `visual-presentation.md` H3 | Subtitle lines share one left edge, not one center |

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
