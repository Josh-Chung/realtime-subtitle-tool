# Selection translation: product requirements

The PRD for GitHub issue #7. It answers the user requirements in
[selection-translation.md](selection-translation.md), the URD: its
requirements and open points are what "requirement N" and "URD open
point N" name here. Split from that file on 2026-12-19, as it neared
32 KB, with no word changed.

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
  Since 2026-12-19 the log records each request (`lookup_warmed`) and, with
  it and with each `lookup_answered`, how many connections the connector
  has opened so far: the same number again means the connection held.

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
- It holds the lookups the history gets (each translation the popup
  shows), while `[lookups] save` is on, read at each lookup; the flow
  hands them over off the GUI thread. A line break inside a text becomes
  a space, as in the transcript, so each lookup is those four lines.
- A folder that cannot be written is told once, in a tray notification
  as the transcript's is, until where lookups go changes; with no folder
  to write, the lookup is not saved. Its notice never clears the
  session's saving marks. Built 2026-12-19.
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
  entry** (on; the popup's Don't tell me again turns it off) -- built
  with F1 and F4. Settings → Saving: **Save lookups**.
- Save lookups built 2026-12-19: the tray switch and Settings → Saving's
  Lookups group apply from the next lookup, with or without a session; the
  OneDrive warning names lookups, and while it is on the history's note
  says each lookup is also in the day's file.
- The window's shown or hidden state is saved whenever it changes (tray,
  Ctrl+Alt+H, the tray icon) and applied at start. Starting a session shows
  the window (URD open point 8). Built 2026-12-19: all four go through one
  controller step, so the window, the tray's check mark and the kept
  setting always agree; a click on the icon of a window already shown
  keeps nothing new.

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
- Checked 2026-12-19: every #7 line is in both scripts (the catalog scan);
  "lookups" is a term-list entry, so 划词记录 / 劃詞紀錄 is checked in each
  line; the popup in every state, the history window, the tray and the
  two settings groups show no English in either script but names (Win+V,
  `--set-key`), every label fits in all three languages, and the lookups
  file's notices are looked up.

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
- Built 2026-12-19: requirements rows 11 and 21-24; section 9 of both
  friends' guides; the README's feature and privacy lists; the lookup
  path in the data flow diagram; `llms.txt`; Pot under "Ideas only" in
  the licenses (GPL-3.0, read from GitHub); and
  [the instruction-file proposals](instruction-file-proposals-2026-12-19.md).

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
- Run 2026-12-19 ([test report](test_report.md)): the lookup trace test
  covers the B1 disk scan, the network scan and the key scan for lookups;
  every check passed, and Claude and OpenAI are BLOCKED for want of a key.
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
