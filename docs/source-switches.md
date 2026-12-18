# Source switches on the window

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`) for GitHub issue #1, started
2026-12-18.

## User requirements (URD)

**Status: confirmed by Josh, 2026-12-18.**

### The need

Issue #1 (Josh): "I often wanna turn on or off the microphone, because after
I finished a talk, the app will recognize the environment audio if the
microphone is always on." The issue says the source switches are in the
Settings window only.

What the code has today:

- **The tray menu already switches each source during a session**
  (`ui/tray.py`, "PC audio" and "Microphone"; DI4). A source switched off
  lets its device go at once, and its sentence in progress is kept as a
  final. The choice is remembered for the next session.
- **The window has no switch.** Its only buttons are Start and Stop.
- **Nothing works while the window is locked.** A locked window lets every
  click through to the program beneath it, and its buttons are hidden.
- **Nothing on the window shows a source is off.** The only stream mark,
  "stopped", means recognition failed; a source the user switched off shows
  nothing.

Josh's choices (2026-12-18): **switch buttons on the window plus a
microphone hotkey**, and **a quiet "Mic off" mark** while a source is off.

### Requirements

1. **Two switch buttons on the subtitle window,** "PC" and "Mic" (the same
   short labels as the line tags), beside Start and Stop. They show and hide
   with Start and Stop: while the window is unlocked, and, in a theme that
   shows its controls only under the mouse during a session, only then.
2. **Each button shows whether its source is on,** and on and off differ by
   more than color: they must still differ in a greyscale copy (H5).
3. **A click switches that source at once,** exactly as the tray does now:
   during a session the source stops or starts listening, and a sentence in
   progress is kept; while no session runs, it sets the source for the next
   Start. The choice is remembered.
4. **A third global hotkey: turn the microphone on or off.** Default
   Ctrl+Alt+M, changeable in Settings beside the other two. It works whether
   the window is locked, unlocked or hidden, and does what a click on "Mic"
   does. A combination Windows refuses is reported, as for the other two.
5. **A status mark while a source is off.** While a session runs with a
   source switched off, the window shows "Mic off" or "PC audio off" at the
   top right, among the other status marks, with an icon (H5). It shows
   whether the window is locked or not, so a hotkey press is confirmed on
   screen. It is not the "stopped" mark: that one still means a failure.
6. **Every switch stays in step.** The window buttons, the tray's check
   marks, the Settings sources and the hotkey all act on the one setting;
   whichever is used, the others show the new state at once.
7. **Both sources may be off at once,** as with the tray today: the session
   keeps running, hears nothing, and shows both marks.
8. **Nothing else changes:** devices are only listened to (B3), and
   recognition, translation, saving and the window's layout of lines stay as
   they are.

### Who and where

Josh and the friends who use the tool, on every PC it runs on. The buttons
serve a mouse user with the window unlocked; the hotkey serves a locked or
hidden window, or a full-screen video.

### Success criteria

- In a running session, one click on "Mic" or one press of Ctrl+Alt+M stops
  the microphone: no new microphone line starts after it, and "Mic off"
  shows at the window's next update (within one 40 ms UI tick). A second
  click or press starts it again, and the mark goes.
- After any switch, the window buttons, the tray and Settings agree.

### Checked by tests in seconds (gate item 5)

- A click on each button switches the right source to the right state.
- The buttons are hidden while locked and shown while unlocked; each shows
  the state it was given, and on and off differ in a greyscale copy.
- The model gives "Mic off" exactly while a session runs with the
  microphone off: none while stopped, none while it is on; the same for
  "PC audio off".
- The hotkey is registered as `toggle_microphone` with Ctrl+Alt+M by
  default, and a press flips the microphone.
- After a switch from the window, the hotkey or the tray, all three show the
  same state.
- The new marks' text meets the contrast bar in every theme (V1).

### Open points (Claude's defaults; change any at review)

1. **A source already off at Start shows its mark too** (default), like a
   muted-microphone icon in a call app, so a microphone left off from last
   time is not forgotten. Cost: a friend who uses PC audio only sees "Mic
   off" in every session. The other choice: show the mark only after a
   switch during the session.
2. **The hotkey while no session runs** sets the microphone for the next
   Start, as the tray does (default). The window shows no mark then, since
   marks belong to a running session; the "Mic" button and the tray show
   the state. The other choice: the key does nothing while stopped.
3. **Ctrl+Alt+M** as the default: M for microphone, beside S and H. If
   another program holds it, the app says so and you pick another.
4. **No hotkey for PC audio:** you asked for the microphone; PC audio
   switches by button or tray.

### Out of scope

- A hotkey for PC audio (open point 4).
- Turning the microphone off by itself after a long silence: a separate
  idea, which can be filed as its own issue if you want it.
- Any change to a device's own settings (B3).

### Rule changes this needs

Agents may not edit the instruction files, so these go to their manager as
a proposal after the PRD is confirmed:

- **DI4** (`subtitle-output.md`) says "two global hotkeys". It would say
  three: show/hide the window, start/stop session, and microphone on/off.
- **The Settings Contract's hotkey row** (`phase-1-discovery.md`) would add
  Ctrl+Alt+M. The project's own copy in `docs/requirements.md` row 11 is
  updated with the code.

## Product requirements (PRD)

**Status: confirmed by Josh, 2026-12-18.**

Path A (build), on `feature/window-source-switches`. Every switch goes
through the controller's one `set_source`, which the tray already uses: it
saves the choice, starts or stops the source in a running session, and
tells the tray and an open Settings window (`gui.py`). Nothing new decides
what a switch does; the new parts only call it and show its result.

### Features

**F1. Two switch buttons on the window** (`ui/subtitle_window.py`)

- "PC" and "Mic" (`SHORT_LABELS`) after Start and Stop, in the same row.
  The row's gap between the two pairs is wider than the gap inside each
  pair, so Start/Stop and PC/Mic read as two groups (H2). They show and
  hide with Start and Stop (requirement 1), and stay clickable while a
  session runs or not.
- **On:** the accent fill of Start and Stop.
  **Off:** drawn like a line's PC / Mic tag: the panel's own fill, at the
  panel's opacity as a disabled Start or Stop is, a hairline rounded box and
  the label in the theme's mark color. On and off then differ in fill,
  outline and text color, which survives a greyscale copy (H5): 92-99% of
  the button's pixels change by a tenth of the grey range or more, the least
  in Light glass. The outline is kept, invisible, while on, so a switch never
  changes the button's size. The label is not struck through: Josh at the
  live check, 2026-12-18 (the first build struck it).
- **Under the mouse** (issue #3): an on button deepens one step, as Start
  does; an off one brightens its outline and label to the original line's
  color. Both colors are ones each theme already checks against the bar
  (V1), so no new color is added. The pointer stays an arrow.
- The window gains `source_toggled(str, bool)`, the tray's own signal, and
  `set_sources(dict)`, which shows each source's state without sending a
  click back.

**F2. The microphone hotkey** (`app/controller.py`, `config/defaults.toml`,
`ui/settings_general.py`)

- `toggle_microphone = "Ctrl+Alt+M"` in `[hotkeys]`; registered with the
  other two at launch, and a refused combination is reported the same way.
  A user's saved settings are laid over the defaults (`infra/settings.py`),
  so an existing install gets the new hotkey with no migration.
- A press calls `set_source(MICROPHONE, not <its current state>)`: the
  same as a click on "Mic", whether a session runs or not.
- Settings' hotkey list gains a third row, "Turn the microphone on or off",
  changeable like the other two.

**F3. The "off" marks** (`pipeline/session.py`, `ui/subtitle_model.py`,
`ui/subtitle_window.py`)

- They travel on the UI queue, in order with the lines, as the saving marks
  already do. `SessionStarted` also lists the sources listening at Start,
  and the session puts a new `SourceSwitched(source, on)` on the queue each
  time a source starts or stops mid-session (none for a switch that changes
  nothing, or one that comes after Stop). The mark shows within one UI tick
  of the switch; the microphone's last line, which still passes the
  coordinator, may reach the window a moment after it.
- The model shows "PC audio off" and "Mic off" for each source not
  listening while a session runs (open point 1: a source already off at
  Start shows its mark too). `SessionStopped` clears them, so a stopped
  window shows none.
- Order among the marks: REC, Saving, PC audio off, Mic off, then stream
  trouble and translation marks.
- A new mark kind `SOURCE_OFF` with its own icon, an outlined circle with a
  slash, unlike every other mark's shape (H5).

**F4. Everything shows the same state** (`app/controller.py`)

- The controller's `_show_state` also calls `window.set_sources`, and
  `window.source_toggled` connects to `set_source`, as the tray's does.

**F5. Docs** (Living Documentation)

- `docs/requirements.md` row 11 (hotkeys) adds Ctrl+Alt+M.
- `README.md`, `docs/friends-readme.md` and `docs/friends-readme.zh-CN.md`:
  the window's PC / Mic buttons, the third hotkey and the "off" mark.
- `docs/instruction-file-proposals-2026-12-18.md` for the instruction
  files' manager: DI4's third hotkey, the Settings Contract's hotkey row,
  and H3's "centered subtitles stay centered", which no longer matches the
  left-aligned lines Josh chose on 2026-12-18 (issue #6).
- `llms.txt` lists both new docs.

### Affected milestones and rules

- **M5** (window, tray, hotkeys): DI1 (the window's controls), DI3 (status
  marks), DI4 (a third hotkey; the tray menu does not change).
- **Visual rules:** H2 (two button groups), H5 (on/off and the new mark
  without color alone), G4 (rounded boxes), T1-T5 (every value a named
  token; the raw-value scan), V1 (contrast).
- **Settings Contract:** row 11 (hotkeys). The sources row is unchanged:
  the same two switches, reached from more places.
- **Sessions:** a source started or stopped mid-session works as today
  (DI4, `Session.start_source` / `stop_source`); only its queue notice is
  new.
- **B3:** unchanged. Stopping a source lets its device go; nothing on the
  device changes.
- **PC-test impact: none.** Recognition, its model and its speed do not
  change; a source switched off only lowers CPU use.

### Tests start from

- `tests/ui/test_subtitle_window.py`: the existing window fixtures. Clicks
  are `button.click()` and states are set directly, never by moving the
  real mouse pointer (MEMORY rule 12). The greyscale check compares the two
  buttons' grabbed pixels after removing color.
- `tests/ui/test_subtitle_model.py`: `SessionStarted` with sources,
  `SourceSwitched` and `SessionStopped` items fed in queue order.
- `tests/pipeline/test_session.py`: `start_source` and `stop_source` put
  one `SourceSwitched` each, and none for a source already in that state.
- `tests/app/test_controller.py`: its fake hotkeys, tray and window; a
  `toggle_microphone` press, a window click and a tray click all reach the
  same state in all three.
- `tests/ui/test_settings_general.py` and `tests/ui/test_hotkeys.py`: three
  hotkey rows, and the default combination.
- Contrast: the new mark and the off button use the mark color, and the
  off button under the mouse the original line's color; both are already
  checked against every theme's panel (`tests/ui/test_theme.py`), so no new
  contrast test is added -- it could not be seen to fail.
  `tests/ui/test_raw_values.py` scans the new code.
- Each new test is seen to fail before its code is written.

### How it is checked by hand

After the tests pass, Josh runs the app from the branch: a click on each
button during a session, Ctrl+Alt+M with the window locked, and the marks
and tray agreeing. Nothing is merged before that check.
