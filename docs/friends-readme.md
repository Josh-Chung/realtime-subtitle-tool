# Realtime Subtitles: a guide for friends

中文版: [friends-readme.zh-CN.md](friends-readme.zh-CN.md)

Realtime Subtitles shows live subtitles for everything your PC plays and
everything your microphone hears: each line in the language it was spoken
(English or Chinese, or both in one sentence), with its translation beneath
it. It also translates text you select in any program (section 9).

You need Windows 10 (22H2) or Windows 11, 64-bit, and an internet connection
for translation and for one download on the first start. The app is free;
translation uses your own key (section 5).

Each task below fits on one screen:

1. [Install](#1-install)
2. [First start: the speech model](#2-first-start-the-speech-model)
3. [Choose your microphone](#3-choose-your-microphone)
4. [Start and stop subtitles](#4-start-and-stop-subtitles)
5. [Translation: the free Microsoft key](#5-translation-the-free-microsoft-key)
6. [Paid AI translation, and where you live](#6-paid-ai-translation-and-where-you-live)
7. [Test my PC](#7-test-my-pc)
8. [Saving transcripts and audio](#8-saving-transcripts-and-audio)
9. [Look up selected text](#9-look-up-selected-text)
10. [Updating and uninstalling](#10-updating-and-uninstalling)

---

## 1. Install

1. Download `RealtimeSubtitles-Setup-<version>.exe` from the project's
   [Releases page](https://github.com/Josh-Chung/realtime-subtitle-tool/releases),
   or use the copy the person who shared the app gave you. If your browser
   says the file is not commonly downloaded, choose to keep it.
2. Double-click the file. Windows shows **"Windows protected your PC"**,
   because the installer is not signed (code signing is left out of
   version 1). Click **More info**, then **Run anyway**. Do this only for a
   file from a source you trust.
3. The installer needs no administrator rights: it installs for you alone,
   into your own folder (`%LOCALAPPDATA%\Programs\Realtime Subtitles`), and
   adds **Realtime Subtitles** to the Start menu.
4. At the end, leave **Launch Realtime Subtitles** ticked and click
   **Finish**.

**If Windows blocks it and shows no Run anyway:** that is Smart App Control,
found on some newly installed Windows 11 PCs. It blocks unsigned apps unless
Microsoft's service already trusts them, and it has no way to allow a single
app (Microsoft's [Smart App Control FAQ](https://support.microsoft.com/en-us/windows/smart-app-control-frequently-asked-questions-285ea03d-fa88-4d56-882e-6698afdb7003) and
[App & browser control](https://support.microsoft.com/en-us/windows/security/windows-security/app-browser-control-in-the-windows-security-app)
pages, read 2026-12-13). To see whether it is on, open **Windows Security**,
then **App & browser control**, then **Smart App Control settings**. It
shows **On**, **Evaluation mode** (which blocks nothing) or **Off**. While it
is on, the app cannot be installed on that PC. Turning it off is your choice,
and it lowers your PC's protection. Microsoft's pages disagree on whether it
can be turned back on without resetting Windows, so be ready for it to stay
off.

---

## 2. First start: the speech model

Speech is recognized on your PC, so what you hear and say never leaves it.
That needs a speech model, downloaded once (about 615 MB).

1. On the first start, a window names the model, its size, where it comes
   from and where it goes. Nothing is downloaded until you click
   **Download**.
2. A bar shows the progress. **Cancel** stops it; what arrived is kept, and
   the next **Download** continues from there.
3. Every file is checked against its checksum. A file that does not match
   is deleted and named; click **Retry**.

The model goes to `%LOCALAPPDATA%\RealtimeSubtitles\models`. Uninstalling
removes it.

**Where the app lives:** its icon sits in the taskbar's notification area,
near the clock (it may hide behind the **^** arrow). Right-click the icon
for every control; click it to bring the subtitle window back.

---

## 3. Choose your microphone

Right-click the tray icon, then **Settings...**, then the **Sources** page.

- **Device:** pick your microphone by name, or **Windows default**. Plugged
  one in just now? Click **Refresh**. A chosen microphone that is unplugged
  stays chosen and shows "(not connected)"; the app never swaps in another.
- **Input:** shown only for an audio interface with more than one input
  (a Focusrite Scarlett 2i2, for example). Pick the input your microphone is
  plugged into: **Input 1** or **Input 2**. **Both, mixed** halves the voice
  and adds the other input's noise.
- **Level:** speak to see your level. Too quiet or too loud? Turn the gain
  knob on the interface, or use Windows Sound settings. The app only
  listens: it never changes a volume, a sample rate or your default devices.

Use headphones if you can: with speakers, the microphone hears the PC audio
again, so a line can show twice. The app drops most of these echoes.

A change made while subtitles run applies from the next session.

---

## 4. Start and stop subtitles

- **Start:** right-click the tray icon, then **Start session**, or press
  **Ctrl+Alt+S**. The subtitle window shows each original line with its
  translation line beneath it, scrolling up.
- **Stop:** **Stop session**, or **Ctrl+Alt+S** again.
- **Show or hide the window:** **Ctrl+Alt+H**, or **Show subtitle window**
  in the tray menu. A window hidden when you quit stays hidden at the next
  start.
- **Microphone on or off:** **Ctrl+Alt+M**, which works even while the
  window is locked or hidden.
- **Move and resize:** drag the window, or drag its edges. **Lock window**
  in the tray menu makes clicks pass through it; **Reset position** brings
  it back to its starting place.
- **Two sources:** **PC audio** (everything the PC plays) and
  **Microphone** each have a switch in the tray menu, and a button on the
  window -- **PC** and **Mic**, beside Start and Stop while the window is
  unlocked. Either can be switched off or on during a session; the other
  keeps running. A source that is off shows "PC audio off" or "Mic off" at
  the window's top right.

More in **Settings...**: the hotkeys and "Start a session when the app
opens" (**General**), the window's look (**Subtitles**).

**Language:** the app's menus, settings and notices follow Windows' display
language -- English, Simplified Chinese or Traditional Chinese, and English
for any other. To pick one yourself: **Settings...**, **General**,
**Interface language**, then **Restart now**.

---

## 5. Translation: the free Microsoft key

Translation needs your own key. Microsoft Translator's free tier gives
2 million characters a month (Microsoft's
[pricing page](https://azure.microsoft.com/en-us/pricing/details/translator/),
read 2026-12-10). Without a key, the original lines still show, with no
translation line.

**Get a free key** (Microsoft's page
[Create a Translator resource](https://learn.microsoft.com/en-us/azure/ai-services/translator/create-translator-resource),
updated 2026-11-24, read 2026-12-12):

1. You need an Azure account; sign in to the Azure portal.
2. Create a **Translator** resource. Fill in the subscription, a resource
   group (a new one with any name is fine), **Region: Global**, a name of
   your choice (Azure asks for one no one else uses), and **Pricing tier:
   Free F0**. Each subscription can have only one free resource.
3. Open the resource, then **Keys and Endpoint** (under Resource
   Management), and copy a key.

**Put it in the app:** **Settings...**, then **Translation**.

1. **Provider:** Microsoft Translator.
2. **New key:** paste it, then click **Keep key**. It is kept in Windows
   Credential Manager, shown masked, and never written to a file.
3. **Region:** leave it empty for a Global resource.
4. Click **Test**: it sends two fixed test lines (never your speech) and
   shows the replies.

The **Usage this month** line counts what was sent. At 90% the app warns
you. At the limit, translation pauses with a notice until the next month,
while the original lines continue. The app never switches to a paid
provider by itself: the tray menu offers **Switch translator...**, which
shows the estimated cost, and only your click switches.

---

## 6. Paid AI translation, and where you live

Instead of Microsoft, you can choose **Claude**, **OpenAI (GPT)**,
**xAI (Grok)**, **DeepSeek**, or **Custom (OpenAI-compatible)** in
**Settings...**, **Translation**.

- **Your own key, your own bill.** Create a key on the provider's own
  website, then paste it in **New key** and click **Keep key**. The provider
  bills you. The page shows each provider's estimated cost an hour, at the
  prices listed when this version was built (check the provider's current
  price), and this month's usage.
- **Claude with no key:** works only after you sign in with Anthropic's
  `ant` command-line tool (`ant auth login`), which uses a Claude Console
  account. That is separate from a claude.ai subscription. A key is the
  simpler path.
- **What is sent:** only the text of each finished sentence. Audio never
  leaves your PC.

**Where you live matters.** Providers serve different countries and
regions. Before you enter a key, check your provider's current list. What
the providers' own pages said on 2026-12-12:

- **Claude (Anthropic) and OpenAI:** their lists of supported countries and
  regions include Taiwan, and do not include mainland China, Hong Kong or
  Macau ([Anthropic](https://www.anthropic.com/supported-countries),
  [OpenAI](https://developers.openai.com/api/docs/supported-countries)).
- **Microsoft:** Azure in China is a separate cloud, operated by 21Vianet,
  and its accounts need a Chinese company
  ([Microsoft](https://learn.microsoft.com/en-us/azure/ai-services/translator/sovereign-clouds)).
  This app uses Microsoft's global service only. Whether that service
  answers from mainland China was not checked.
- **DeepSeek and xAI:** not checked; see their own pages.

---

## 7. Test my PC

Test my PC checks whether your PC keeps up with live subtitles.

1. Stop any session, then right-click the tray icon and choose
   **Test my PC**. Click **Start**.
2. It plays a public test slice (six minutes of people talking in English
   and Chinese; 12 MB, downloaded the first time) through the speech model
   on both sources at once, for 10 minutes. If that is too slow, it tries
   1 thread, then one source, up to 30 minutes in all. No microphone or
   speaker is opened. Use the PC as you usually do, plugged in.
3. It ends with a recommendation and a button that applies it, for example
   **Use 1 thread**, or **Turn off PC audio**. **Cancel** stops the test and
   changes nothing.

The results are numbers only (speed, lag, processor, memory and accuracy),
kept in `%LOCALAPPDATA%\RealtimeSubtitles\pc-test`. They are about your PC
alone.

---

## 8. Saving transcripts and audio

Nothing from speech is saved unless you turn saving on. Both switches are
in the tray menu, and in **Settings...**, **Saving**:

- **Save transcript:** the session's lines as plain text (.txt), subtitles
  (.srt), or both.
- **Save audio (MP3):** the session's audio, both sources mixed. While a
  session records, the window shows a red **REC** dot.

**Ask first.** Recording other people can need their consent where you
live.

**Where files go:** the save folder, `Documents\Realtime Subtitles` unless
you choose another (**Settings...**, **Saving**, **Browse...**). The tray's
**Open save folder** opens it; saved lookups go there too (section 9). A
session's files are named by its start time, such as `2026-12-13_20-15.txt`
with the `.srt` and `.mp3` beside it, and a file is never overwritten. If the folder is inside OneDrive, the app
warns you, because OneDrive uploads what is saved there; pick a local folder
to keep your files on this PC.

A switch turned on during a session applies from the next session; a switch
turned off stops saving at once.

---

## 9. Look up selected text

Select text in any program -- a web page, a chat, a document or a PDF --
and press **Ctrl+Alt+T**. A popup by the mouse pointer shows the text and,
under it, its translation ("..." until it arrives). **Copy** copies the
translation; **Esc** or a click anywhere else closes the popup.

- It works with or without a session, and while the subtitle window is
  hidden or locked. To change the hotkey: **Settings...**, **General**.
- It uses the translator you chose (sections 5 and 6) and counts toward
  its quota. When the free limit is reached, the popup says translation is
  paused and offers **Switch translator...**; the app never switches to a
  paid one by itself.
- **What is sent:** only the text you selected, when you press the hotkey.
  Text that looks private -- a key, a card number, an ID number, a
  password -- is not sent until you choose **Hide them and send the rest**,
  **Send anyway** or **Cancel**; a hidden part never leaves your PC. Over
  2,000 characters, the popup asks first, with the estimated cost on a paid
  translator.

**Programs that keep their selection to themselves,** such as WeChat and
Telegram. The popup asks each time whether to read the text by copying:
**Read it by copying** (this once), **Always read it by copying**, or
**Don't copy**. Copying means:

- The text is on the clipboard for a moment, where programs that watch the
  clipboard can see it; then your clipboard is put back.
- The copy is removed from clipboard history (**Win+V**). If your clipboard
  history syncs to your other devices, the copy may reach them before it is
  removed.
- When clipboard history is full (25 entries), a copy may push out its
  oldest unpinned entry, and the popup tells you. Pin the entries you want
  to keep in **Win+V**.

The app never copies in a terminal, VS Code, Kindle (which copies only with
its own Copy button) or a program run as administrator. **Settings...**,
**General** changes the choice: **Ask first**, **Yes** or **No**.

**Your lookups:** **Lookups...** in the tray menu lists this run's lookups,
newest first, each with **Copy**. They are kept in memory only: quitting the
app or **Clear** forgets them. To keep them, turn on **Save lookups** (tray
menu, or **Settings...**, **Saving**; off by default): each lookup is added
to that day's `lookups_YYYY-MM-DD.txt` in the save folder -- its time, the
text and its translation, with a private part you hid saved as `[hidden]`.

**Lookups only:** untick **Show subtitle window** in the tray menu. The
window hides and the app waits in the tray for your lookups; no session is
needed. The app remembers it, so the window stays hidden at the next start.
Click the tray icon or press **Ctrl+Alt+H** to bring it back.

---

## 10. Updating and uninstalling

**Updating:** the app does not update itself. When there is a new version,
quit the app (tray menu, **Quit**), download the new installer and run it,
with the same **More info**, **Run anyway** steps. It replaces the old
version; your settings, your keys and your save folder stay.

**Uninstalling:** Windows Settings, **Apps**, then **Realtime Subtitles**,
then **Uninstall**. It removes the program, the speech model and the test
slice. It keeps your save folder, your settings and Test my PC's results:
they are yours to delete. Your keys also stay in Windows Credential Manager;
to remove one, click **Forget key** in **Settings...**, **Translation**
before you uninstall.
