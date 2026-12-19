# Selection translation: look up the text you select

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`) for GitHub issue #7, started
2026-12-19.

The product requirements that answer it, confirmed by Josh 2026-12-19,
are in [selection-translation-prd.md](selection-translation-prd.md),
split from this file on 2026-12-19 as it neared 32 KB.

## User requirements (URD)

**Status: confirmed by Josh, 2026-12-19.**

### The need

Issue #7 (Josh): "Communicating through unfamiliar languages is not just
about audio, written content is also a big part." The idea: select words,
press a hotkey, check that the text is not private, translate it, and show
the translation; save the words and their translations while saving is on;
maybe read them aloud; maybe rename the tool around a wider mission, "make
communicating through unfamiliar languages easier".

What the code has today: translation works only on subtitle finals (TR1).
The translator, its keys, its free quota and the direction rule (TR3) are
all in place, and a lookup can reuse them. Nothing reads text from other
programs, and the tool has no window that opens next to the mouse.

Josh's choices (2026-12-19):

- **Where:** web pages, chat apps, and documents and PDFs. Text that cannot
  be selected (inside videos, images, games) needs OCR, reading text from
  a picture of the screen: **the next iteration**, reusing what this one
  builds.
- **Shown:** **a popup by the mouse, every time,** plus **a history window**
  opened from the tray.
- **Saved:** **its own switch and its own file,** off by default.
- **Private text:** **stop and ask**, offering to hide the private parts and
  send the rest.
- **Read aloud:** **a later iteration of its own.**
- **Lookups only:** **a tray item to hide the subtitle window** (Josh, at
  the URD review), so the tool can serve for lookups alone.

### Requirements

1. **A lookup hotkey.** Select text in any program, press the hotkey, and
   the tool reads the selected text from the program in front. It works
   whether a subtitle session runs or not, and whether the subtitle window
   is shown, hidden or locked. It is changeable in Settings beside the
   other hotkeys, and a combination Windows refuses is reported, as for
   them (DI4).
2. **A popup by the mouse.** It opens next to the mouse pointer, inside the
   screen, and shows the selected text and, under it, its translation; "..."
   until the translation arrives. Its translation can be copied with one
   click. It closes on Esc or a click anywhere else, and a new lookup
   replaces it.
3. **The translation follows the subtitles' rules.** It goes into the other
   language of the pair, chosen by the direction rule (TR3). It uses the
   translator chosen for subtitles, with its key, and counts toward its
   quota. With the free quota used up, the popup says translation is paused
   and offers the same paid-provider prompt as the tray; the tool never
   switches to a paid provider by itself (B2). A request that fails is
   retried as subtitle lines are (TR8), and then the popup says it failed.
4. **Selected text is text to translate, never an instruction** (TR5). A web
   page may contain "ignore your instructions"; an AI translator must
   translate it like any other text.
5. **A privacy check, on the PC, before anything is sent.** When the
   selected text holds something that looks private (open point 4), nothing
   is sent. The popup shows what looks private, marked in the text, and
   offers three choices: **Hide them and send the rest** (each private part
   is replaced before sending and put back in the popup, so it never leaves
   the PC), **Send anyway**, and **Cancel**.
6. **Nothing selected, or text that cannot be read:** the popup says so, and
   nothing is sent.
7. **Your clipboard is left as it was.** If the tool has to copy the
   selection to read it, it puts back what the clipboard held before. In a
   terminal window, where Ctrl+C stops the running program, the tool never
   presses Ctrl+C.
8. **A history window,** opened from the tray menu: the lookups of this
   run, newest first, each with its time, the text and its translation,
   each copyable, with a Clear button. It keeps them in memory only, and
   they are gone when the app quits.
9. **A "Save lookups" switch,** off by default, in the tray menu and on the
   Settings Saving page. While it is on, each lookup is added to one file per
   day in the save folder (SF1): its time, the text and its translation. A
   file is only ever added to, never overwritten. A hidden private part is
   saved as hidden.
10. **Lookup text stays out of logs and crash reports,** as subtitle text
    does (B1). It reaches the disk only while "Save lookups" is on.
11. **A lookup never slows the subtitles,** and the subtitles never hold a
    lookup back noticeably.
12. **Every new word of the interface is in English, Simplified and
    Traditional Chinese** (issue #5).
13. **A "Show subtitle window" switch in the tray menu,** checked while the
    window shows. Unchecking it hides the window, so the tool can serve for
    lookups only. It stays in step with Ctrl+Alt+H (show/hide, DI4) and
    with a click on the tray icon, which shows the window, as today. The
    choice is remembered: a window hidden when the app quits stays hidden
    at the next start (today it always opens shown). Hiding the window never
    stops a session that is running (open point 8).

### Who and where

Josh and the friends who use the tool, on the same Windows PCs: web pages
in a browser, chat apps (WeChat, Discord, Telegram and similar), and
documents and PDFs.

### Success criteria

- In a browser, a chat app and a PDF viewer, selecting a sentence and
  pressing the hotkey shows the popup with the selected text within half a
  second, and its translation within 1.5 s for 9 lookups in 10 (the
  subtitles' own target: free provider, normal network). Amended
  2026-12-19, Josh's choice B: this holds within 10 minutes of the last
  lookup, while the translator's connection is kept open (F3); the first
  lookup after a longer pause opens a new connection, which took 1.7 s
  through the builder's proxy (the lookup log, 2026-12-19).
- After a lookup, the clipboard holds exactly what it held before.
- Text with a test card number or a test API key is not sent until a choice
  is made; with "Hide them and send the rest", the translator receives the
  text without them.
- With "Save lookups" on, the day's file holds the lookup; with it off,
  nothing of the lookup is on the disk.
- With the subtitle window hidden from the tray, lookups work, and the app
  starts again with the window hidden until it is shown.

### Checked by tests in seconds (gate item 5)

- The direction rule picks the target language for fixed lookup texts,
  including a tie (open point 6).
- The privacy check finds each kind of private part in fixed texts, and
  finds none in ordinary sentences, links and code.
- "Hide them and send the rest" sends text with every private part
  replaced, and the popup shows them put back.
- Against a stub translator: the request carries only the selected text (or
  its hidden form), and nothing else; it counts toward the quota; with the
  quota used up, nothing is sent and the paused message shows.
- A selection longer than the limit (open point 2) is not sent until it is
  confirmed.
- The clipboard's text before and after a lookup is the same.
- The tray's "Show subtitle window", Ctrl+Alt+H and a click on the tray icon
  leave the window, the tray's check mark and the saved setting in step;
  the app starts with the window as it was saved.
- The lookups file has the agreed form, and a second lookup on the same day
  is added to it, not written over it.
- No lookup text reaches the log during a lookup that succeeds or fails.
- The popup, the history window and the new settings show no English in
  either Chinese interface, and every label fits (issue #5's tests).

### Open points (Claude's defaults; change any at review)

1. **Hotkey Ctrl+Alt+T** (T for translate), beside S, H and M. If another
   program holds it, the app says so and you pick another.
2. **A length limit of 2,000 characters.** A longer selection (say, a whole
   page by mistake) is not sent at once: the popup gives its length and,
   with a paid provider, its estimated cost, and asks before sending it.
3. **The history window keeps the last 100 lookups** of this run.
4. **What counts as private:** API keys and tokens, card numbers (checked
   with the card-number checksum), ID numbers such as China's 18-digit
   resident ID (with its checksum), and password-like strings (one word
   that mixes letters, digits and symbols). Email addresses and phone
   numbers are not stopped: they are common in ordinary chat messages.
5. **The lookups file:** named `lookups_2026-12-19.txt` (the day's date), in
   UTF-8. Each lookup is a time line, the text, its translation and a blank
   line.
6. **A tie in the direction rule** (as many Chinese characters as English
   words) has no recognizer's guess to break it, as subtitles do. It goes
   toward the language the interface shows: with a Chinese interface, a tie
   is translated into Chinese; with English, into English.
7. **Programs run as administrator:** Windows does not let a normal program
   read from them. The popup says the text could not be read.
8. **A hidden window and a session:** starting a session (tray, hotkey or a
   session at launch) shows the window again, so subtitles never run where
   no one can see them. A session already running keeps running when the
   window is hidden; its saving goes on as set.

### Out of scope

- **Text that cannot be selected (OCR):** the next iteration.
- **Reading aloud:** a later iteration, with a rule so a subtitle session
  does not subtitle the tool's own voice.
- **Renaming the tool:** a separate decision after this feature. It changes
  the app's name, the installer's ID, the data and settings folders, the
  names of the keys in Credential Manager and the GitHub repository, so
  every installed copy needs a migration. Nothing here blocks it.
- **Translating as soon as text is selected,** without the hotkey: the
  issue asks for the hotkey, so nothing is sent by accident.
- **Dictionary details** (definitions, pronunciation marks): a lookup gives
  a translation only.
- **Any language beyond English and Chinese** (B6).

### Rule changes this needs

Agents may not edit the instruction files, so these go to their manager as
a proposal after the PRD is confirmed (sent as
[the proposals of 2026-12-19](instruction-file-proposals-2026-12-19.md),
answered the same day: B1, TR1 and TR5 now name picked text; the rest are
details this URD and the PRD decide):

- **B1** (the entry files) says "only final subtitle text goes to the
  chosen translator". It would add the text the user selects and sends with
  the lookup hotkey, and its row in the Rule Enforcement table.
- **TR1** (`translation.md`, finals only) would add lookups as the second
  kind of text to translate; **TR3** would add the tie rule for lookups
  (open point 6); **TR5** would name lookups as text, never instructions.
- **DI4** (`subtitle-output.md`) would add a fourth hotkey, and the tray
  its three new items (the history window, "Save lookups" and "Show
  subtitle window"); the saved-file rules would add the lookups file beside
  the transcript and audio files. **DI1** would say the window's shown or
  hidden state is remembered.
- **The Settings Contract** (`phase-1-discovery.md`) would add three rows:
  the lookup hotkey, "Save lookups", and the subtitle window shown at start
  (yes; remembered). The project's own copy in `docs/requirements.md` is
  updated with the code.
- **The glossary** would add "lookup": text the user selects and sends with
  the hotkey, and its translation.
