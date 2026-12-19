---
id: audio-and-recognition
scope: "Capture rules CA1-CA6 (two read-only streams, input channel, silence watchdog, device changes, echo guard), session rules SE1-SE3 (Start, Stop, what a session holds), and recognition rules RE1-RE8 (engine interface, streaming, shortlist, the PC test, model files, Test my PC, falling behind, one sentence per line)"
read-when: "Before code or tests that open an audio device, run a session, recognize speech or choose a model (milestones M1-M3), and when the user asks to re-run the PC test"
depends-on: [glossary]
priority: P0
tags: [audio, capture, sessions, recognition, pc-test]
---

# Audio Capture, Sessions and Recognition

> **Scope:** how sound gets from the PC and the microphone to text: two
> capture streams that only listen, the session that frames them, and the
> local recognizer chosen by a test run on the user's own PC. Translation,
> display and saved files live in `translation.md` and `subtitle-output.md`.

---

## Capture rules

### CA1. Two independent streams

**If opening capture** -> run two independent streams, each with its own
recognizer: PC audio through WASAPI loopback of the default output device, and
the microphone the user picked by name (default: Windows' default recording
device). Remember the choice by device name, not by index -- indexes change
when a device is plugged in. One stream failing never stops the other.

Each source has a source switch: in the tray, in Settings, on the window
(`subtitle-output.md` DI1) and, for the microphone, on a hotkey (DI4). All of
them act on one remembered setting. Switched off during a session, a source
stops listening: its device is released at once, and its open sentence is
still closed as a final (RE1 counts the gap as silence). Switched on, it joins
the session at once. While no session runs, the switch sets the source for
the next Start.

### CA2. Audio interfaces and the input channel

**If the chosen microphone is a multi-channel input** (a USB audio interface
such as a Focusrite Scarlett 2i2, which Windows lists as "Analogue 1 + 2") ->
the user picks the input channel: Input 1, Input 2, or Both mixed. Never
average all channels by default: averaging a voice channel with an empty one
halves the voice level and adds the other input's noise. Settings show a live
level meter with "too quiet" and "clipping" hints, so the user can set the
interface's gain knob -- on the interface, never from the tool (CA3).

### CA3. Read-only device access

**If opening any device** -> open it in shared mode at the device's own
format, and convert the tool's own copy of the audio to 16 kHz mono for the
recognizer. Never exclusive mode, and never change a device setting -- sample
rate, gain, volume or Windows' default devices (entry file B3) -- so other
programs using the same device are unaffected. **If another program holds the
device or changes its sample rate** (a DAW using ASIO) -> show "in use by
another program", retry every few seconds, and never crash.

### CA4. Silence watchdog

**If loopback packets stop** -> WASAPI loopback delivers nothing while nothing
plays, so the last sentence would never end. Feed silence into the PC stream
for as long as packets stop, so endpoint detection closes the open sentence
after the line-closing silence and the stream keeps the session's time
(RE1).

### CA5. Device changes

**If a device appears, disappears or the Windows default changes**
(headphones, Bluetooth, a USB interface) -> reopen capture within about 2
seconds, without restarting the app. An unplugged microphone shows
"Microphone disconnected" and its stream resumes on its own when the device
returns.

### CA6. Echo guard

**If a microphone final nearly repeats PC text from the last few seconds**
-> drop it: never shown, never translated, never saved. "Nearly repeats" is
measured as containment, so a fragment of a longer PC sentence counts: a
similarity of at least 0.8 -- one minus the edit distance between the
microphone final and its best-matching stretch of the PC text, over the
microphone final's length. The PC text is every PC final whose end time is
within 5 seconds before the microphone final's end, including the open PC
sentence's current partial (a microphone final can close before the PC
sentence it repeats); with one sentence per line on, that partial holds only
its open piece. A short microphone final -- fewer than 4 units, each
English word and each Chinese character counting as one, as in
`translation.md` TR3 -- is dropped only when it matches a whole PC final or
the whole open PC sentence, never on a fragment match: a short reply is more
likely the user than an echo. With one sentence per line on (RE8), the guard
joins the recent PC lines in spoken order before comparing, so an echo that
spans two of them still matches. These values are starting points, tuned
on the PC-test recordings run through the live pipeline at M3, with one
sentence per line set as the user runs it, and recorded in the Settings
Contract. With
speakers, the microphone hears the PC audio again; with headphones it does
not, so settings recommend headphones. Settings also offer "mute microphone
while PC audio plays", off by default -- it would block the user talking over
a video.

---

## Session rules

### SE1. What a session is

**If the app starts** -> it opens stopped, holding no device, and shows a
Start button. The setting "Start a session at launch" is off by default. A session
runs from Start to Stop; Start and Stop are in the tray menu, on the subtitle
window while it is unlocked, and on a global hotkey.

### SE2. Start

**If the user presses Start** -> open the chosen sources; read the saving
switches and the save folder now; if saving is on, open new files whose times
count from zero. Turning a saving switch on, or changing the save folder,
during a session applies from the next session, so one session's files
always share one clock. Switching saving off takes effect at once: that file
is flushed and closed where it stands, stays valid, and the session goes on
without it -- a request to stop recording is honored immediately.

### SE3. Stop

**If the user presses Stop or quits** -> end the open sentence as a final,
through RE8 while one sentence per line is on, so pieces already sent are not
repeated; wait at most 5 seconds for pending translations, then mark the rest "not
translated"; flush and close the files; release every device, so Windows shows
the microphone as unused. The window keeps the last lines, dimmed.

---

## Recognition rules

### RE1. Engine interface

**If writing recognition code** -> put every model behind one engine
interface: audio in; partial and final events out, each with text, source,
start and end time, and a language guess. Times are the session's time: a
gap in a stream's audio -- loopback silence (CA4), a microphone unplugged,
busy or switched off -- counts as that much silence, so saved files line up
(`subtitle-output.md` AF3) and the delay targets in `phase-2-execution.md`
Step 3 can be timed. A model change is a configuration change, never a code
change.

### RE2. Streaming first

**If configuring a streaming model** -> feed chunks of 480-960 ms, not 160 ms:
the model's own results table shows small chunks costing accuracy. Two-pass or
phrase-by-phrase decoding replaces streaming only through the RE4 decision
rule.

### RE3. Shortlist and licenses

**If choosing candidates** -> test this shortlist, all of which run in
sherpa-onnx:

1. **X-ASR-zh-en, streaming -- the default.** Apache-2.0, punctuation and
   casing, 0.16B parameters. No published mixed-language or CPU figures.
2. The 2023 sherpa-onnx bilingual zh-en streaming Zipformer, plus a separate
   punctuation model (it has none of its own).
3. SenseVoice-Small with Silero VAD (phrase by phrase).

Read each candidate's current name, files and license on its model card --
never from memory (entry file B4) -- and record each license before testing;
drop a candidate whose license forbids redistribution (B5). Leave out
Qwen3-ASR and Whisper on a CPU-only PC: both were reported below real time on
CPU, and Whisper does not stream. A new candidate joins the shortlist only
through RE4.

### RE4. The PC test (the selection gate)

**If choosing or re-checking the model** (the first build, a new PC, a new
candidate) -> run the PC test on the target PC (another person's PC uses
Test my PC, RE6, and its result never changes the project's default model):

- **Test set:** a slice of a public Mandarin-English code-switching test set
  whose license allows this use; about 5 minutes of the user's own mixed
  speech, recorded through the microphone and input channel they will
  actually use; and 5 minutes of typical PC audio -- while those play, the
  microphone also records them through the speakers, giving the echo guard
  (CA6) its tuning data at no extra time. Record the user only with
  their consent, and keep the PC-test recordings only as the test set.
- **Reference text:** for the user's recordings, drafted by an offline model
  **outside** the shortlist, so no candidate grades its own draft, then
  corrected by the user. The public slice brings its own reference text.
- **Accuracy:** mixed error rate -- character error rate on Chinese, word
  error rate on English.
- **Speed:** real-time factor at most 0.5 per stream, **with both streams
  running for 10 minutes or more** -- laptops slow down under sustained load.
- **Decision rule:** among candidates that pass the speed bar, the lowest
  mixed error rate wins. The default wins a tie within 1 point, or any unclear
  result. Two-pass (streaming partials, each final re-decoded offline) or
  phrase-by-phrase decoding replaces streaming only if it beats it by 3 points
  or more and still passes the speed bar. If no candidate passes the speed
  bar, try the RE7 options (fewer threads, larger chunks, one stream only)
  and measure again; if none passes then, stop and escalate -- a missed speed
  bar is never an unclear result. A pass that needs one stream only, or
  chunks beyond RE2's range, is a shortfall: escalate it too. A
  phrase-by-phrase win is a shortfall too: phrase-by-phrase decoding shows no
  partial text, so Step 3's partial target cannot be met, the echo guard
  loses its open-sentence match (CA6), and falling behind has no partials to
  drop (RE7); escalate it with the accuracy it gains.
- **Open item:** whether X-ASR's text-format setting changes its punctuation;
  settle it during the PC test and record the answer in the report.
- **Time limit:** about 2 hours of agent work. A gate that cannot run keeps
  the default and is reported BLOCKED, with the reason and the steps the user
  runs to settle it.
- **Record:** every candidate's error rate and real-time factor, its license,
  the chosen model and the date, in `docs/pc-test-report.md`. `MEMORY.md`
  Decision Memory holds the chosen model, the date and a link to the report;
  the numbers stay in the report. When the chosen model changes (the first
  build included), write its default silence after speech, read from its
  runtime's settings, into the Settings Contract's line-closing silence row,
  and show the number to the user with the model choice. Record too
  whether it punctuates as it streams or only when its line closes: one
  sentence per line (RE8) can close pieces early only with the first.

The user's time is about 10 minutes of recording plus correcting the drafted
reference text: roughly 30-45 minutes, once.

### RE5. Model files

**If a model is needed at run time** -> download it on first run with a
progress bar, pin every file by SHA-256, and refuse it on a mismatch with a
message and a retry. A pin comes from the publisher's published checksum
(Hugging Face lists one for every large file), recorded with its source and
date in the model manifest; a file without one is pinned by the agent at
build time, from a download whose size matches the publisher's, and the
manifest says so. The app never pins at run time. Never bundle model files in the installer: they would
multiply its size and tie a model update to a new release.

### RE6. Test my PC

**If shipping the app** -> include "Test my PC". It runs the RE4 speed
measurement with both streams, and the accuracy measurement on the public test
slice, on the friend's own hardware, then recommends a model and settings for
that PC (threads, chunk size, one or two streams). The public slice is
downloaded like a model (RE5) only when its license allows redistribution;
otherwise Test my PC measures speed only and says so.

### RE7. Falling behind

**If a stream's backlog passes 3 seconds** -> show a "falling behind" mark and
drop partials until the stream catches up -- never a silent, growing lag.
Lines are still cut (RE8): the cut reads every partial, and only the
window's copy is dropped. A PC that fails the speed bar is told its options:
fewer threads, larger chunks, or one stream only.

### RE8. One sentence per line

**If one sentence per line is on** (the default; a Settings Contract row) ->
a line ends at each sentence end as the text streams in, so lines stay
short; with a model that punctuates as it streams, each sentence's
translation also starts at once. An engine line -- what the recognizer
closes after the line-closing silence or at its length limit -- runs to
that limit on talks and videos, holding several sentences.

- **Where to cut:** a line ends at 。？！ and ? !, and at an English "." once
  a space follows it or when the engine line closes, so "3.5" stays whole.
  A run of end marks ("?!") arriving in one partial stays with its
  sentence; a mark with no words before it starts no line of its own and
  joins the next piece. A comma -- ，、；： at once; , ; : only before a
  space, so "1,000" stays whole -- cuts its sentence the moment it appears
  when the part before it is wider than 30, a Chinese character counting
  as 1, an English word or a number as 2; punctuation and spaces count 0.
  A sentence that grows wider than 40 with no such comma before that point
  is cut after its last comma that keeps the first part within 40; that
  cut is made in the first partial where its sentence grows wider than 40.
  Either way the rest is cut the same way, measured from the cut, and a cut
  never moves. A stretch with no comma stays whole until its next comma or
  its end. The text is read in order, so each cut depends only on the text
  before it: a final cut all at once gets the same pieces as the same text
  streamed in.
- **After the engine, for any model:** the cut reads the engine's events and
  never resets the recognizer, so its own pause and length rules still close
  engine lines. A model that punctuates as it streams gets each piece -- one
  line the cut makes -- closed the moment its cut appears. A model that
  punctuates only when its line closes, or gives finals only, has that final
  cut, with its time shared out by width; the PC test records which kind the
  chosen model is (RE4).
- **Fixed text only:** a piece closes early only while each new partial
  begins with the text already closed. If one does not, early closing stops
  until the engine line closes, and the rest of its final is cut then.
  Pieces already closed stay as sent; when the final does not begin with
  them either, the rest starts after as many words as the closed text holds
  -- each Chinese character and each English word or number counting as
  one, punctuation and spaces ignored -- without the punctuation that
  follows them, so a reworded stretch is never sent twice. No word is
  dropped, added or changed by the cut, and joined back together, the lines
  equal the engine's text whenever the final keeps the closed text.
- **Each piece is a final:** translated (`translation.md` TR1), checked by
  the echo guard (CA6) and saved (`subtitle-output.md` TF1-TF5) on its own.
  A piece closed early ends where the first partial that showed its cut
  ended; the next starts where the last partial without its first word
  ended. The open partial carries its own piece's start, so spoken order
  (TF5) never waits for the whole engine line. Microsoft's character count
  is unchanged; a paid AI provider gets one request per piece, the unit
  TR7's hourly estimate counts.
- **The switch:** in Settings and the tray, both always showing the same
  state. A change takes effect at the end of the engine line in progress:
  inside one, the engine's text still holds the pieces already sent, so
  switching there would drop or double words. Off, the engine's own lines
  pass unchanged; it is better off for music, where the cuts fall inside
  song phrases.
- **Both sources** get sentence lines. The PC test and Test my PC choose a
  model without them: recognition itself is unchanged, so RE4 is not re-run.
