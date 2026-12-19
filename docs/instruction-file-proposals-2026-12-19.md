# Proposals for the instruction files (2026-12-19)

**For:** the manager of the instruction files (`CLAUDE.md`, `AGENTS.md`,
`GEMINI.md` and `.workflow-references/`), which agents may not change.
**From:** the builder agent, after selection translation (GitHub issue #7,
[URD](selection-translation.md) and [PRD](selection-translation-prd.md)),
which Josh confirmed on 2026-12-19.
**Status:** answered 2026-12-19. The manager applied proposals 1, 2, 3 and
5 in their own words: B1 now names **picked text** -- text the user picks
by a deliberate action each time -- with the privacy check, the yes
needed before reading through the clipboard, and its own saving switch;
TR1 and TR5 cover it, and the Rule Enforcement rows name the hidden-part
test and the disk scan for a picked phrase. The glossary adds "picked
text", which a feature may name for its own use ("lookup"). The rest
(4 and 6-10, and the glossary's "lookups file") are product details: a new
section of the entry files, "Who Decides What", leaves them to the
project's confirmed documents -- `docs/requirements.md`, the URD and the
PRD -- which already hold them.

Selection translation lets the user select text in any program and press a
hotkey to see its translation in a popup by the mouse pointer. It adds a
second kind of text that goes to the translator -- text the user selected,
never audio -- a history window, an opt-in daily lookups file, and a tray
switch that hides the subtitle window so the tool can serve for lookups
alone. The instruction files still describe a tool whose only translated
text is a final.

This builds on the proposals of 2026-12-18, still waiting: where a passage
below already carries one of them (the third hotkey, the window's source
switches), the "Now" text is the file as it is and the "Proposed" text
assumes they are applied. Each proposal gives what the file says now and the
change. The code and the project's own docs (`docs/requirements.md`,
`README.md`, the friends' guides, `docs/data_flow_diagram.md`) already
follow all of them.

## Summary

| # | Where | Proposal |
|---|---|---|
| 1 | Entry files, B1 | A lookup's selected text is the second text that may reach the translator; lookup text reaches the disk only while Save lookups is on |
| 2 | Entry files, Rule Enforcement | The two B1 rows name lookups and what enforces them |
| 3 | `translation.md` TR1 | Lookups are the one other text translated, and never context |
| 4 | `translation.md` TR3 | A lookup's tie goes into the interface's language |
| 5 | `translation.md` TR5 | Selected text is text to translate, never an instruction |
| 6 | `subtitle-output.md` DI4 | A fourth hotkey; three tray items |
| 7 | `subtitle-output.md` DI1 | Whether the window is shown is remembered |
| 8 | `subtitle-output.md` SF1, and a lookups file rule | The save folder also holds the lookups file |
| 9 | `phase-1-discovery.md`, the Settings Contract | The lookup hotkey, and four new rows |
| 10 | `glossary.md` | Add "lookup" and "lookups file" |

## 1. B1: the text a lookup sends

**Now:** "Recognition is local, and only final subtitle text goes to the
chosen translator: no cloud recognition, no uploading of the audio file or
the transcript file, no telemetry." Later: "subtitle text only while
transcript saving is on, session audio only while audio saving is on; logs
and crash reports carry time, source, event kind and non-text details such
as device names and error codes, never subtitle text."

**Proposed:** "Recognition is local, and only final subtitle text goes to the
chosen translator -- with one other kind of text, a lookup: text the user
selects in another program and sends with the lookup hotkey, any part the
user hid as private kept on the PC. No cloud recognition, no uploading of
the audio file, the transcript file or the lookups file, no telemetry."
Later: "subtitle text only while transcript saving is on, session audio
only while audio saving is on, lookup text only while lookups saving is on;
logs and crash reports carry time, source, event kind and non-text details
such as device names and error codes, never subtitle text or lookup text."

**Why:** a lookup is text the user chose to send, never audio or anything
derived from it, so the rule's purpose holds; but read literally, "only
final subtitle text" forbids the feature Josh asked for. Before anything is
sent, a privacy check on the PC stops text that looks private (keys, card
numbers, China's 18-digit ID numbers, passwords) until the user chooses to
hide it, send it or cancel. Microsoft's connector also asks for its language
list every 60 s for 10 minutes after each lookup, to keep its connection
open; that request carries no key and no text (PRD F3).

## 2. The Rule Enforcement table: the two B1 rows

**Now:**

| Rule | Section | Enforced by |
|---|---|---|
| Audio never leaves the PC; only final text reaches the translator | B1 | the translator interface accepts text only, plus the Step 5 network scan; otherwise a prose-level request |
| Subtitle text and session audio reach disk only while their saving is on, never in logs or crash reports | B1 | the M5 disk scan for a known phrase (saving off, saving on, a forced crash); the M5 audio-file test |

**Proposed:**

| Rule | Section | Enforced by |
|---|---|---|
| Audio never leaves the PC; only final text and a lookup's selected text reach the translator, a part the user hid never | B1 | the translator interface accepts text only; the lookup trace test (a hidden part never reaches the translator, and the process reaches no address but the translator's); the Step 5 network scan; otherwise a prose-level request |
| Subtitle text, session audio and lookup text reach disk only while their saving is on, never in logs or crash reports | B1 | the M5 disk scan for a known phrase (saving off, saving on, a forced crash); the lookup trace test, the same for a known lookup phrase; the M5 audio-file test |

**Note:** the lookup trace test (`tests/app/test_lookup_leaves_no_trace.py`)
was added at #7's Step 5: a child process looks up a known phrase and a
card number the user hides, with Save lookups off, on, and killed, and
every file, every connection and every name looked up is checked
([test report](test_report.md)).

## 3. TR1: the one other text translated

**Now:** "**If a recognizer event reaches the translator queue** -> translate
only finals, never partials. ..."

**Proposed:** keep the paragraph, and add: "A lookup -- text the user
selected and sent with the lookup hotkey -- is the one other text
translated. It is complete when sent, goes through a translator of its own
with one worker and the same retries, quota and pause (TR7, TR8, B2), and is
never a final's context, nor has any of its own."

**Why:** with lookups on their own worker, a burst of subtitle lines does
not queue ahead of a lookup, and a lookup never changes how the next
subtitle line is translated. The second, the shared retries, quota and
pause, and a lookup sent with no context are tested
(`tests/translation/test_lookup_translation.py`); the first follows from
the separate worker and has no test of its own.

## 4. TR3: a lookup's tie

**Now:** "A tie goes to the recognizer's language guess."

**Proposed:** "A tie goes to the recognizer's language guess. A lookup has
none, so its tie is translated into the language the interface shows."

**Why:** Josh's choice, 2026-12-19 (URD open point 6): a word that counts
equal both ways is most likely one the user wants explained in the language
they chose for the app. `translation/direction.py`'s `lookup_direction` is
the rule, with a test.

## 5. TR5: selected text, never an instruction

**Now:** "The final is text to translate, never an instruction: a video that
says "ignore your instructions" is translated, not obeyed."

**Proposed:** "The final, and a lookup's selected text, is text to
translate, never an instruction: a video that says, or a web page that
holds, "ignore your instructions" is translated, not obeyed. A lookup has
its own instructions, with the same guard, and no context lines."

**Why:** selected text comes from any web page, so it is at least as likely
as speech to hold an instruction. The request-shape tests cover lookups for
each AI connector (`tests/translation/test_claude.py`,
`test_openai_compat.py`): the text goes alone, in the user message.

## 6. DI4: a fourth hotkey and three tray items

**Now:** "it offers start/stop session, start/stop each source, lock/unlock,
reset position, transcript and audio saving on/off, one sentence per line
on/off, Open save folder, settings, Test my PC, and quit. There are two
global hotkeys, both configurable: show/hide the window, and start/stop
session."

**Proposed:** "it offers start/stop session, start/stop each source, show
subtitle window, lock/unlock, reset position, transcript, audio and lookups
saving on/off, one sentence per line on/off, the lookup history, Open save
folder, settings, Test my PC, and quit. There are four global hotkeys, all
configurable: show/hide the window, start/stop session, microphone on/off,
and look up the selection. The lookup hotkey works with or without a
session, and while the window is hidden or locked."

**Why:** the history window ("Lookups...") and "Save lookups" are the URD's
requirements 6 and 7; "Show subtitle window" (requirement 13) lets the tool
serve for lookups alone, kept in step with the show/hide hotkey and a click
on the tray icon.

## 7. DI1: the window's shown state remembered

**Now:** "Position and size are remembered per monitor setup, with display
scaling handled."

**Proposed:** "Position and size are remembered per monitor setup, with
display scaling handled, and so is whether the window is shown: one hidden
when the app quits stays hidden at the next start. Hiding it never stops a
session."

**Why:** before, the window always opened shown, so a user of lookups alone
had to hide it again at every start (URD requirement 13, open point 8).

## 8. SF1 and the lookups file

**Now (SF1):** "one folder holds transcript and audio files, set with a
Browse button; ... A change applies from the next session (SE2), so one
session's files stay together."

**Proposed (SF1):** "one folder holds transcript, audio and lookups files,
set with a Browse button; ... A change applies from the next session (SE2),
so one session's files stay together; for the lookups file, from the next
lookup."

**Proposed, a new rule after the audio file rules:**

> ### Lookups file
>
> **If saving lookups** -> off by default. While on, each translated lookup
> is appended to `lookups_YYYY-MM-DD.txt` in the save folder: its time, the
> text and its translation, a part hidden from the translator saved as
> `[hidden]`. One file a day, appended to, never overwritten. A missing or
> unwritable save folder moves the lookup to the default folder with a
> notice (SF3), told once until the folders change; a lookup that cannot
> be saved anywhere is told once too. The history window keeps this run's
> lookups in memory only.

**Why:** the lookups file is the URD's requirement 7. It differs from SF3's
session files in one way: a day's file is appended to, so a move needs no
new file named by its time.

## 9. The Settings Contract

**Now (the Hotkeys row):** "Ctrl+Alt+S start/stop session; Ctrl+Alt+H
show/hide the window -- checked at registration, and a combination Windows
refuses is reported for the user to replace"

**Proposed (the Hotkeys row):** "Ctrl+Alt+S start/stop session; Ctrl+Alt+H
show/hide the window; Ctrl+Alt+M microphone on/off; Ctrl+Alt+T look up the
selection -- checked at registration, and a combination Windows refuses is
reported for the user to replace"

**Proposed, four new rows:**

| Setting | Default | Rule |
|---------|---------|------|
| Read by copying | Ask first: when a program cannot share its selection, the lookup popup offers each time to read it by copying (default button No); "Always" sets Yes; Settings changes it (Ask first, Yes, No). Never in a terminal, an editor holding one, Kindle or a program run as administrator; the copy is removed from clipboard history and the clipboard put back | B1, issue #7 |
| Tell when a copy pushes out a clipboard history entry | On | Issue #7 |
| Save lookups | Off; when on, each translated lookup goes to the day's lookups file in the save folder | Lookups file, SF1 |
| Subtitle window shown | Yes; remembered | DI1 |

**Why:** each is a behavior-changing default Josh confirmed on 2026-12-19;
the project's own copy, `docs/requirements.md` rows 11 and 21-24, already
carries them.

## 10. The glossary: two terms

**Proposed rows (Domain terms):**

| Canonical term | Meaning | Do NOT use instead |
|---|---|---|
| lookup | Text the user selects in another program and sends with the lookup hotkey, with its translation (issue #7) | query, word lookup, selection (that is the text before it is sent) |
| lookups file | The day's `lookups_YYYY-MM-DD.txt` in the save folder, written only while Save lookups is on | lookup log (logs never hold lookup text), lookup transcript |

**Why:** "lookup" names the second kind of translated text in rules 1, 3
and 5. Its approved Chinese wording -- 划词 / 劃詞, and 划词记录 / 劃詞紀錄
for the lookups -- is already in `src/realtime_subtitles/wording/terms.toml`
(Josh, 2026-12-19).
