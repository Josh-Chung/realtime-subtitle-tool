---
id: subtitle-output
scope: "Output rules: the subtitle window, themes, layout, tray and hotkeys (DI1-DI4), the transcript file in plain text and SRT (TF1-TF5), the audio file (AF1-AF5), and the save folder (SF1-SF3)"
read-when: "Before code or tests for the subtitle window, themes, tray, hotkeys, settings, the transcript file, the audio file or the save folder (milestone M5), and when the user changes any of them"
depends-on: [audio-and-recognition, translation, visual-presentation, glossary]
priority: P0
tags: [display, window, themes, transcript, srt, audio-file, save-folder]
---

# Subtitle Window and Saved Files

> **Scope:** what the user sees and what the tool keeps. The window's look is
> governed by `visual-presentation.md` (tokens, color, structure, V1); this
> file says what the window and the files must do.

---

## Display rules

### DI1. The subtitle window

**If building the subtitle window** -> frameless, always on top. Unlocked, it
is moved by dragging, resized from its edges, and shows its Start and Stop
buttons and a source switch for each source, PC and Mic (CA1); locked, it is
click-through -- mouse clicks pass to the program beneath. Position and size
are remembered per monitor setup, with display scaling handled. A saved
position on no connected screen (a monitor was unplugged) moves back onto the
main screen; "Reset position" puts the window at the bottom center of the
main screen.

### DI2. Themes

**If adding or changing a theme** -> four are built in: *Dark glass* (the
default: a dark see-through background, light text), *Light glass*, *Outline
only* (no background, outlined text, like film subtitles) and *High
contrast*. On top of a theme the user sets the font, font size, background
opacity, visible line pairs, and the colors of the original and translation
lines. Every change shows at once, without a restart. A theme is a set of
named tokens, and the user's changes override named tokens, never raw values
in the layout code (`visual-presentation.md` T1-T3). A color below the
contrast bar (V1) gets a warning and is still allowed.

### DI3. Layout

**If laying out subtitles** -> each subtitle is the original line with the
translation line beneath it, smaller and in a quieter tone. The newest pair is
at the bottom and older pairs scroll up; three pairs are visible by default.
The live partial line is lighter until it becomes final. A translation not yet
back shows "...". A source mark tells microphone lines from PC lines (on by
default, can be hidden). Status marks -- saving (TF1), recording (AF1), a
source switched off (CA1), falling behind (RE7), stopped (SE3), not translated
(TR8) -- each carry an icon and a text label, never color alone. The mark for
a source switched off ("PC audio off", "Mic off") shows while a session runs
with that source off, whether the window is locked or not. It is the user's
choice, not a fault, so it never looks like stopped or a device problem.

### DI4. Tray menu and hotkeys

**If building the tray menu** -> it offers start/stop session, start/stop
each source, lock/unlock, reset position, transcript and audio saving on/off,
one sentence per line on/off, Open save folder, settings, Test my PC, and quit. There are three global
hotkeys, all configurable: show/hide the window, start/stop session, and
microphone on/off. The last is the microphone's source switch (CA1) for
when the window's buttons cannot be reached, so it works while the window is
locked or hidden. A combination Windows refuses to register is reported, and
the user picks another.

---

## Transcript file rules

### TF1. Off by default

**If transcript saving is off** -> a session creates no file. A switch in
settings and in the tray turns saving on. The window shows a small saving mark
("Saving") while the current session is writing a transcript file -- not
merely while the switch is on: a switch turned on mid-session shows "applies
from the next session" beside it, and a switch turned off stops saving at
once (SE2).

### TF2. Formats and files

**If transcript saving is on** -> two formats, each a checkbox: plain text
(on by default) and SRT (off by default); both can be on at once. One file per
format per session, UTF-8 without BOM, in the save folder (SF1), named by the
session's start time -- for example `2026-12-08_14-03.txt` and
`2026-12-08_14-03.srt`.

### TF3. Plain text

**If writing a plain-text entry** -> one entry per final: clock time, source
mark, the original line, and the translation beneath it.

```
[14:03:21] [PC]  So the main idea of this talk is that we should start small.
                 这次演讲的主要观点是我们应该从小处着手。
[14:03:30] [Mic] 这个 PR 我等下 review
                 I'll review this PR in a moment.
```

### TF4. SRT

**If writing an SRT cue** -> one numbered cue per final. Times are the
final's start and end, counted from the session's start, in `HH:MM:SS,mmm`
form. The cue text is the original line, then the translation line;
microphone cues start with "[Mic]". A cue lasts at least 1 second, so a short
phrase stays readable; a cue lengthened this way may overlap the next cue,
which short sentence lines (`audio-and-recognition.md` RE8) make common. Cues
from the two sources may overlap in time; SRT allows it.

```
1
00:00:12,480 --> 00:00:16,020
So the main idea of this talk is that we should start small.
这次演讲的主要观点是我们应该从小处着手。

2
00:00:21,300 --> 00:00:22,900
[Mic] 这个 PR 我等下 review
I'll review this PR in a moment.
```

The times line up exactly with the session's audio file (AF3); with any other
recording, only if it started with the session -- otherwise the user shifts
them in the player. The settings say so next to the checkbox.

### TF5. Order and flushing

**If a final is ready to save** -> write entries and cues in spoken order,
by start time across both sources. Each waits until its translation arrives
or fails (then it is marked "not translated"), and until every saved final
spoken before it is written; then it is flushed at once, so a crash loses at most
the finals still waiting. Partials and echo-dropped lines are never saved.

---

## Audio file rules

### AF1. Off by default

**If audio saving is off** -> a session creates no audio file. Audio saving
has its own switch in settings and in the tray, separate from transcript
saving. The window and the tray icon show a red recording dot labeled "REC"
while the current session is recording -- not merely while the switch is on:
a switch turned on mid-session shows "applies from the next session" beside
it, and a switch turned off stops saving at once (SE2). The settings note beside the switch that recording other
people can need their consent where the user lives.

### AF2. One mixed MP3 per session

**If audio saving is on** -> write one MP3 per session to the save folder,
named by the session's start time (`2026-12-08_14-03.mp3`). Both sources are
mixed into one track from the 16 kHz copies the recognizers use: speech
quality, 32 kbps, about 15 MB an hour. The mix never clips. With speakers, the
microphone also hears the PC audio, so the file holds it twice, slightly
delayed; the settings recommend headphones. The encoder library and its
license are settled at build time (`packaging-and-release.md` PK4).

### AF3. Same clock as the SRT

**If a source delivers nothing** -- loopback during silence, a microphone
unplugged, busy or switched off -> the file holds silence for that stretch,
so its time is the session's time and every SRT cue lines up with it.

### AF4. Crash-safe writing

**If writing audio** -> write and flush at least once a second; a crash loses
at most the last 2 seconds, and the file plays up to that point.

### AF5. Disk space

**If free disk space falls below 1 GB** -> audio saving stops with a notice,
while subtitles and the transcript file continue.

---

## Save folder rules

### SF1. One folder for both files

**If choosing where files go** -> one folder holds transcript and audio
files, set with a Browse button; the default is
`Documents\Realtime Subtitles\`. A change applies from the next session (SE2),
so one session's files stay together. The tray's "Open save folder" opens it.

### SF2. OneDrive warning

**If the folder is inside OneDrive** (detected from OneDrive's environment
variables) -> show a warning that OneDrive uploads what is saved there. On
many Windows 11 PCs OneDrive syncs Documents, so the default folder can be
affected; the warning lets the user choose a local folder.

### SF3. A missing or lost folder

**If the folder is missing, read-only or lost mid-session** (a USB drive
unplugged) -> saving moves to the default folder with a notice, as new files
named by the time of the move, whose times count from the move. The part
already flushed stays where it was. Files are the user's: the tool never
deletes or uploads them.
