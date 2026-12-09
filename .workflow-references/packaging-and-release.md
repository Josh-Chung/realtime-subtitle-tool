---
id: packaging-and-release
scope: "Packaging and release rules PK1-PK7: the one-folder build from locked requirements, the per-user installer, the first-run model download, third-party license notices, the clean Windows Sandbox test, the unsigned-build notes, and the friends' README"
read-when: "Before building the exe or the installer (milestones M1 and M6), before any release, and when the user asks to release a build"
depends-on: [audio-and-recognition, translation, glossary]
priority: P0
tags: [packaging, installer, release, licenses, sandbox]
---

# Packaging and Release

> **Scope:** how the tool reaches a friend's PC as a Windows app that runs
> without Python installed. Packaging risk is retired first (milestone M1)
> and proved again at release (M6).

---

### PK1. The build

**If building the app** -> PyInstaller one-folder build, never one-file: a
one-file exe unpacks itself into a temp folder on every start, which is slow
and often flagged by antivirus tools. Build on Windows from locked
requirements with hashes (every package pinned to an exact version and
verified by hash on install), so a rebuild months later produces the same
app.

### PK2. The installer

**If building the installer** -> wrap the one-folder build in an Inno Setup
per-user installer: it installs under the user's own profile, needs no admin
rights, adds a Start menu entry, and ships an uninstaller. Uninstalling
removes the program and its downloaded models, and leaves the save folder and
the user's settings: those are the user's.

### PK3. First run

**If the app runs for the first time** -> it downloads the models it needs
(`audio-and-recognition.md` RE5) with a progress bar, checks each file's
SHA-256, and shows a clear message with a retry when the network fails or a
check does not match. The app shows the download size before it starts.

### PK4. Licenses

**If bundling a library or downloading a model** -> list it, with its license
and source, in the third-party notices file shipped with the app (entry file
B5). LGPL libraries -- an MP3 encoder is the likely one -- stay separate DLLs,
which the one-folder build keeps replaceable. Choose the MP3 encoder at build
time: one the packaged build can bundle under a license that allows it,
checked by writing a 10-second MP3 from the packaged exe. If none qualifies,
stop and report to the user; never switch the audio format silently.

### PK5. The clean-sandbox test

**If a build is a release candidate** -> install it in a clean Windows
Sandbox, start it, and have it decode the bundled test WAV: the exit code 0
and the decoded text are the evidence. Windows Sandbox needs Windows 10 or 11
Pro or Enterprise with the feature turned on; without it, use a fresh virtual
machine, or mark the test BLOCKED with the steps the user runs to settle it.

### PK6. Unsigned builds

**If releasing** -> the exe is unsigned, so Windows SmartScreen warns on
first start; the friends' README shows the "More info", then "Run anyway"
steps. Code signing and auto-update are out of scope for v1 (entry file B6):
a release is a new installer the user runs.

### PK7. The friends' README

**If writing the friends' README** -> cover: install; the SmartScreen step
(PK6); the first-run download (PK3); choosing the microphone and its input
channel; translation -- the free default, and that each user enters their
own key for any paid provider, plus the region note (`translation.md` TR6),
and, for Claude, that an empty key works only after a sign-in with
Anthropic's `ant` command-line tool (`ant auth login`, a Claude Console
account, separate from a claude.ai subscription) -- a key is the simpler path;
Test my PC; the consent note for audio saving (`subtitle-output.md` AF1); and
where files are saved. Plain words, one screen per task.
