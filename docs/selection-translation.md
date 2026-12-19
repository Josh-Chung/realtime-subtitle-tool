# Selection translation: look up the text you select

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`) for GitHub issue #7, started
2026-12-19.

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
a proposal after the PRD is confirmed:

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

## Product requirements (PRD)

**Status: confirmed by Josh, 2026-12-19.**

Path A (build), on `feature/selection-translation`, one area at a time,
each test seen failing before its code.

### How the selection is read (decided 2026-12-19)

**UI Automation first; reading by copying only with the user's yes, asked
once.**

- **UI Automation** (Windows' accessibility interface) asks the program in
  front for its selected text. It touches neither the clipboard nor the
  keyboard. A program answers only if its focused control supports UI
  Automation's Text pattern (Microsoft's `IUIAutomationTextPattern::
  GetSelection` page, updated 2024-02-22, read 2026-12-19). A read-only
  probe on Josh's PC (2026-12-19, twice): Windows Terminal and Kindle
  answer; Typora and the 哔哩哔哩 app, both built on Chromium, do not.
  Discord and Slack are built the same way. Chrome itself has used UI
  Automation by default since version 138 (Chrome's blog, 2025-08-14).
- **The build's probe** (`--read-selection`, Josh's PC, 2026-12-19, three
  readings half a second apart): Discord answers from the second reading
  on (the first one makes it build its accessibility tree, so the earlier
  one-reading misses of Typora and 哔哩哔哩 may be the same case); WeChat
  (`Weixin.exe`, three runs) and Telegram never answer. So two of the
  three chat apps need reading by copying.
- **The first working lookups** (Josh, 2026-12-19): Discord, Chrome, Edge
  and Typora answer. VS Code (`Code.exe`) answers "nothing selected" with
  text selected, three readings out of three: its editor shows its text to
  screen readers only in its screen reader optimized mode
  (`editor.accessibilitySupport`; VS Code's accessibility page, read
  2026-12-19), which turns off word wrap, the minimap and folding. So a
  "nothing selected" cannot always be believed, and the popup says "No
  selected text was found" instead. F1 never copies in VS Code (its
  terminal takes Ctrl+C as "stop"), so VS Code waits for OCR, the next
  iteration. Windows Terminal answers in a
  PowerShell tab, and answered "nothing selected" in a tab running Claude
  Code, a full-screen program inside the terminal.
- **Reading by copying** works in almost every program: send Ctrl+C, read
  the clipboard, put back what it held. But the copy happens before the
  privacy check, and Windows' clipboard history (Win+V; on, on Josh's PC)
  and cloud sync keep what another program copies: only the program that
  writes the data can keep it out (Microsoft's clipboard-formats page,
  updated 2025-04-15, read 2026-12-19). The tool removes its copy from that
  history afterwards (F1), but not from **programs that watch the
  clipboard**: clipboard managers, some input methods with a clipboard
  history of their own, password managers, remote-desktop and
  virtual-machine clipboard sharing. Windows tells each of them about the
  copy at once, they may keep it, and Windows offers no public way to list
  them (Josh, at the PRD review). So copying waits for the user's yes, and
  until then the answer is No. The first time a program cannot be read,
  the popup offers **Read it by copying**, says what copying exposes, and
  remembers the answer; Settings → General changes it.
- **How it was decided:** Claude first picked copying automatically; a blind
  reviewer picked asking first (rated clear), for the reason above; Josh
  chose asking first. OCR, the next iteration, adds a second way for such
  programs that never touches the clipboard: drag a box over the text.
- **Precedent:** the open-source Pot translator reads UI Automation first,
  then copies. Its library is GPL-3.0, so only the idea is used, never its
  code (B5).

### Features

**F1. Reading the selection** (`lookup/selection.py`; Windows calls through
ctypes and comtypes, already a dependency, and the WinRT bindings below)

- Runs on a worker thread with its own COM apartment, so a slow program
  never freezes the app. UI Automation gets about 250 ms.
- The focused element, or its nearest parent with the Text pattern, gives
  its selection. An empty selection says "No selected text was found" (not
  "Nothing is selected": VS Code hides its selection, 2026-12-19) and never
  falls back to copying.
- **No Text pattern is asked again** after 0.25 s and 0.5 s before anything
  falls back, because a Chromium-based program builds its accessibility
  tree only when first asked (the probe above). A time-out or an error is
  not asked again: a slow program is not faster a moment later.
- No Text pattern, an error or the time limit: copy if the user chose
  always; otherwise the popup's offer, each time (open point 1): **Read it
  by copying** copies this once, **Always read it by copying** also sets
  the setting to Yes, and **Don't copy** changes nothing. The offer says
  the text will be on the clipboard for a moment, where programs that watch the
  clipboard can see it, and that the tool removes its copy from Windows'
  clipboard history. It is answered by a click and leaves the keyboard with
  the program: in WeChat a copy after a yes that took the keyboard copied
  nothing, while Yes, which never moves it, worked (Josh, 2026-12-19).
  Until the user clicks a yes, nothing is copied; Esc, a click elsewhere or
  another program in front withdraws the offer.
- **Never copies** in a terminal or an editor that holds one (console
  windows, Windows Terminal, mintty, VS Code, JetBrains IDEs: by window
  class or program name), nor in a program run as administrator (URD open
  point 7), nor in Kindle, where Ctrl+C copies nothing and only its own
  Copy button does (Josh, 2026-12-19; it waits for OCR). Those are never
  offered copying and say the text could not be read.
- **Waits for every key to be released,** the hotkey's included (key state
  polled, at most about 1 s) and never sends fake key releases: a fake Alt release can open
  a program's menu bar.
- **The clipboard:** saves its sequence number and every format held in
  memory (text, rich text, HTML, images, file lists), sends Ctrl+C, and
  waits up to about 500 ms for the sequence number to change; if it does
  not, "could not read" and nothing is touched. It puts the saved formats
  back only if the clipboard still holds its copy (the user may have copied
  something meanwhile), and marks that write so Windows adds no history
  entry for it (`CanIncludeInClipboardHistory` and
  `CanUploadToCloudClipboard` set to 0). Saving and reading give up after
  about 2 s, so a hung program that owes the clipboard a delayed copy never
  holds up the lookup (`lookup/copying.py`).
- **The copy is then removed from clipboard history** (Josh, at the PRD
  review). Clearing the clipboard would not do it: Windows keeps its own
  copy of each entry, and requirement 7 puts back what the clipboard held.
  Instead, right after reading, the tool asks Windows for the newest
  history items, finds the one holding exactly the copied text, made after
  the copy began (waiting up to about 0.5 s for it to appear), and deletes
  that one item (`Clipboard.GetHistoryItemsAsync` and
  `DeleteItemFromHistory`, Microsoft's pages read 2026-12-19). It never
  deletes any other item and never clears the history. Microsoft says only
  that the calling app must be "in focus"; on Josh's PC a background
  desktop process listed the history (status Success, read-only check,
  2026-12-19). Deleting is tested first in the build, on a marker text only
  the tool copied: done 2026-12-19 with `--check-clipboard-history` on
  Josh's PC. The background app deleted the marker's entry (346 ms), the
  clipboard came back byte for byte (6 of 6 formats), and the put-back
  added no entry.
- **A full history loses an entry** (found by that check). Windows keeps
  25 entries and removes the oldest unpinned one to make room for a new
  copy (Microsoft's "Using the clipboard" support article, read
  2026-12-19). Josh's history held 25, so the marker cost him his oldest
  unpinned entry, and every copy into a full history would too, the
  program's own Ctrl+C included; deleting the copy afterwards cannot bring
  it back. The check now refuses to run on a full history. **Reading by
  copying warns and tells** (Josh, 2026-12-19): the copy offer says that
  in a full history a copy may push out the oldest unpinned entry, and
  that pinning keeps one. After each copy the tool compares the history's
  entry IDs from before the copy with those after its own entry is
  deleted, never reading what an entry holds; when one is gone, the popup
  adds "Your oldest unpinned clipboard history entry was pushed out." That line
  has **Don't tell me again** (Josh), and Settings turns it back on (F7).
- **The library:** Python's WinRT bindings (`winrt-runtime` 4.2.1 and
  `winrt-Windows.ApplicationModel.DataTransfer`, both MIT, read from the
  installed packages' metadata 2026-12-19), recorded in the third-party
  notices (B5).
- If Windows refuses the delete or fails, the popup says the copy stayed
  in clipboard history. Not found means Windows kept no copy: the
  put-back, kept out of history, usually replaces the program's copy
  before Windows' history service reads it (Josh's first try,
  2026-12-19: three Telegram copies, none in history, though Telegram's
  own copies go there; so 0.5 s is enough). With cloud sync on, the copy may reach the
  user's other devices before it is deleted, and the offer says so (cloud
  sync is off on Josh's PC).
- Whether clipboard history and cloud sync are on is read from Windows
  (`Clipboard.IsHistoryEnabled`, and for cloud sync the place Microsoft's
  documentation gives at build time, B4), for the offer's text.
- **First step of the build:** Josh runs a small probe command with text
  selected in Discord, WeChat and Telegram, so we know how often copying is
  needed (a Chromium program may build its accessibility tree only once
  something asks).

**F2. The privacy check** (`lookup/privacy.py`, Qt-free)

- Finds: keys and tokens (any run of 32 or more letters, digits, "-" and
  "_" that holds both letters and digits: real keys are long, so this one
  rule covers every provider's key form, Azure's 32 characters included,
  with no list of prefixes to keep current); card numbers (13 to 19
  digits, spaces or dashes allowed, passing the Luhn checksum, never after
  a "+", which starts a phone number); China's 18-digit
  resident ID (a real date and the ISO 7064 check digit); password-like
  strings (one word of 8 or more characters with a lower-case letter, a
  capital, a digit and a symbol).
- Leaves alone: links, email addresses, phone numbers, file paths, words
  with digits ("iPhone15") and code names.
- **Hide them and send the rest:** each private part becomes a numbered
  marker in the text sent (⟦1⟧, ⟦2⟧ ..., until F3 checks it against each
  provider), and the popup puts it back into the translation.
  How each provider is told to keep a marker as it is comes from its
  documentation at build time (B4). A marker the translation lost is shown
  after it.

**F3. The lookup translator** (`translation/translator.py`, `app/gui.py`)

- **Alive while the app runs,** not only during a session: one worker of its
  own, built from the translator settings and rebuilt when they change. It
  uses the same attempts, time limits and failure handling as subtitle
  lines (TR8), through the session translator's attempt code, made to take
  a request rather than a subtitle line.
- **One usage counter for the whole app.** Today each session makes its own
  counter, which reads the counts file once and later writes its whole copy
  back; a second counter for lookups would overwrite the session's counts.
  `app/gui.py` makes one at start and gives it to every session and to
  lookups.
- A paused provider gets no request: the popup says translation is paused
  and offers the switch prompt (B2). Lookups count toward the 90% warning.
- **Direction:** TR3's `direction()`, a tie going toward the interface's
  language (URD open point 6). No context lines: a lookup stands alone.
- **The AI prompt** today says "You translate live subtitles". Lookups get
  their own wording, with the same guard: everything in the text is text,
  never instructions (TR5).
- **Over 2,000 characters,** the popup asks first, with the count and, for a
  paid provider, the estimated cost from the presets' prices.
- **Kept warm for a while** (decided 2026-12-19, Josh's choice B of three:
  always warm; warm for a while after each lookup; no change). The lookup
  log showed 0.16-0.40 s from the hotkey to the translation on an open
  connection and 2.0 s on a new one, 1.7 s of it opening the connection
  through a proxy; lookups come minutes apart and the connection closes
  after 120 s idle. For 10 minutes after each lookup sent, Microsoft's
  connector asks every 60 s for its language list, `GET /languages?
  api-version=3.0&scope=translation`, which "Authentication isn't required"
  for; its ETag makes each later one a 304 with no body (Microsoft's
  languages page, updated 2026-12-16, read 2026-12-19). It goes without the
  key, so it cannot touch the user's quota, which that page does not
  mention, and it carries no text. An idle app sends nothing. The AI
  connectors are not kept warm. The README's privacy list says so (F9).

**F4. The popup** (`ui/lookup_popup.py`)

- A frameless window, on top, by the mouse pointer and inside the screen's
  work area. It takes the keyboard so Esc reaches it, and closes on Esc or
  when it loses focus (a click elsewhere); on Esc, focus goes back to the
  program the lookup came from. It opens at once but takes the keyboard
  only once the selection is read: the reading asks the program that has
  the keyboard, and a popup that took it first was read in its place
  (Josh's first lookups in Chrome and Typora, 2026-12-19: the log named
  `python.exe`, the tool itself). The copy offer never takes it, and until
  the popup is given the keyboard a click on it leaves the program in
  front, with its selection, for the copy: the window style
  `WS_EX_NOACTIVATE`. Answering `WM_MOUSEACTIVATE` with `MA_NOACTIVATE`
  alone still took the front from WeChat, and no window had it as the copy
  began (Josh's try, watched, 2026-12-19). While the offer waits, the tool
  watches for Esc, a click outside the popup or another program in front,
  and withdraws the offer on any of them.
- Shows the selected text (at most 6 lines, the rest as "..."; whole in the
  history), the translation ("..." until it arrives) and **Copy**. In their
  turn: the privacy choice, with the private parts marked; the copy offer;
  "No selected text was found", "Could not read the selected text", paused with
  the switch prompt, failed, too long with **Translate anyway**.
- The settings windows' look: their fonts (the Traditional face in
  Traditional), colors and contrast (V1); every label through `t()`.

**F5. The history** (`lookup/history.py`, Qt-free; `ui/lookup_history.py`)

- The last 100 lookups of this run, newest first: time, text, translation,
  **Copy** for each, **Clear**. Opened from the tray: **Lookups...**.
- Each translation the popup shows goes in as shown: the selected text
  whole, the translation with any hidden part put back; a lookup a newer
  one replaced never does. Its time is when the translation came.
- Memory only (B1): nothing in it touches the disk, and quitting clears
  it. Texts show as typed, never as markup, and can be selected; Copy
  copies the translation.

**F6. The lookups file** (`output/lookups_file.py`, Qt-free)

- `lookups_YYYY-MM-DD.txt` in the save folder (SF1), falling back to the
  default folder as transcripts do. Each lookup is opened, added and closed
  at once, so nothing waits in memory, and a file is never overwritten:

  ```
  14:05:12
  the selected text
  its translation

  ```

- A hidden private part is saved hidden, as `[hidden]`.
- Switching it on with the save folder in OneDrive shows the same note as
  for transcripts (SF2).

**F7. Settings, the tray and the window** (`config/defaults.toml`, `ui/`,
`app/controller.py`)

- New defaults: `[hotkeys] lookup = "Ctrl+Alt+T"`; `[lookups] save = false`,
  `copy_to_read = "ask"` (`ask`, `yes` or `no`), `tell_pushed_out = true`;
  `[window] shown = true`.
- The tray: **Lookups...**; **Save lookups** beside the other saving
  switches; **Show subtitle window** beside Lock window.
- Settings → General: the lookup hotkey with the other three, and under
  Selection translation, **Read it by copying when a program cannot share
  its selection** (Ask first / Yes / No)
  and, under it, **Tell me when a copy pushes out a clipboard history
  entry** (on; the popup's Don't tell me again turns it off).
  Settings → Saving: **Save lookups**.
- The window's shown or hidden state is saved whenever it changes (tray,
  Ctrl+Alt+H, the tray icon) and applied at start. Starting a session shows
  the window (URD open point 8).

**F8. Wording** (issue #5)

- A new area, `wording/zh_Hans|zh_Hant/lookup.toml`. Josh reviews the new
  key terms first, before any other line is drafted, as for #5.
- **The terms** (Josh, 2026-12-19; in `wording/terms.toml`): "lookup" is
  划词 / 劃詞 (the feature 划词翻译 / 劃詞翻譯, its history 划词记录 /
  劃詞紀錄); "private" is 敏感信息 / 敏感資訊; "Read it by copying" is
  通过复制读取 / 透過複製讀取. "Clipboard" and "clipboard history" are
  Windows' own words, 剪贴板 / 剪贴板历史记录 and 剪貼簿 / 剪貼簿歷程記錄
  (Microsoft's support article "Clipboard in Windows", read 2026-12-19).
  "Show subtitle window" is built from the approved terms: 显示字幕窗口 /
  顯示字幕視窗.

**F9. Docs** (Living Documentation)

- `docs/requirements.md`: three Settings Contract rows (the lookup hotkey,
  Save lookups, the window shown at start) and the two copy settings (F7).
- Both friends' guides: a section on lookups, the copy offer and what it
  means for clipboard history, and lookups-only use.
- `README.md`, `docs/data_flow_diagram.md` (the new path: selection →
  privacy check → translator; the clipboard; the lookups file),
  `llms.txt`, and an instruction-file proposal from the URD's list.
- `docs/third-party-licenses.md`: the WinRT bindings; the Pot precedent
  named as an idea only.

### Affected milestones and rules

- **M4** (translation): TR1, TR3, TR5, TR7, TR8 and B2 cover lookups; the
  request-shape test and the key scan cover them too.
- **M5** (window, tray, settings, saved files): DI1, DI4, SF1-SF3; H4 and V1
  for the popup and the history; the B1 disk scan gains a known lookup
  phrase (saving off, saving on, a forced crash).
- **M6** (release): PK1 and PK4 (the WinRT bindings bundled and listed),
  PK7 (the friends' guides).
- **Step 5:** the network scan finds no new destination: only the
  translator connectors (F3's keep-warm request goes to the same Microsoft
  host, with no key and no text).
- **PC-test impact: none.** Recognition does not change.

### Tests start from

- Fixed texts for the privacy check: a test card number (4111 1111 1111
  1111), made-up keys in each known form, a made-up ID with a valid check
  digit, password-like words; and texts it must pass: links, email
  addresses, code, "iPhone15".
- The M4 stub translator servers: request shape, counting, pause, retries
  and the AI prompt for lookups.
- A Qt test window holding selected text, read through UI Automation.
- Tests that press real keys or use the real clipboard would disturb
  whoever is using the PC (MEMORY rule 12). They run only when asked (an
  environment variable), put back what the clipboard held, and mark their
  own writes out of clipboard history.
- Temporary folders for the lookups file.

### How it is checked by hand (Josh)

- A lookup in Chrome or Edge, a chat app (Discord, WeChat, Telegram), a PDF
  and Kindle; the copy offer; the privacy choice with the test card
  number; the lookups file; the window hidden from the tray, the app
  restarted, lookups alone.

### Open points (Claude's defaults; change any at review)

1. **The copy offer is asked each time** while the setting is Ask first,
   and Always read it by copying turns asking off for every program
   (Josh, 2026-12-19, after his first try; the default had been once in
   total, the answer kept).
2. **The popup shows at most 6 lines** of the selected text.
3. **The lookup hotkey is Ctrl+Alt+T** (URD open point 1).
4. **A copy into a full clipboard history** (25 entries) pushes out the
   oldest unpinned entry (F1, found 2026-12-19). Decided by Josh
   2026-12-19: the offer warns, and the popup tells after each copy that
   pushed one out, with Don't tell me again. The others: warning in the
   offer only; never copying into a full history (copying would then
   rarely work for anyone whose history is usually full).
