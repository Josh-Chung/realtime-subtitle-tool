# One sentence per line

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`), started 2026-12-11 during M5.

## User requirements (URD)

**Status: confirmed by Josh, 2026-12-11.**

### The need

In the window, a PC-audio line often holds several sentences and runs well
past two screen lines (Josh's screenshot, 2026-12-11). Long lines are hard to
read while they scroll, and the translation line waits until the whole block
ends.

The cause: the recognizer closes a final only when the speaker pauses (1.2 s
of silence after speech) or after 20 s of speech (sherpa-onnx's endpoint
defaults). Videos and talks rarely pause that long, so most PC lines end at
the 20-second limit. The glossary itself defines a final as "the fixed text
of one sentence"; today's PC lines are not.

Josh's choice (2026-12-11): **one sentence per line, long ones split.**

### Evidence (2026-12-11, this PC, the chosen model X-ASR)

The PC-test recordings, decoded with the app's own engine. Only counts are
shown here; no recognized text leaves the data folder (B1).

**Lines today:**

| Recording | Lines | Median length | Lines with 2+ sentences | How long a line lasts |
|---|---|---|---|---|
| PC audio, 6 min | 15 | 97 units | 9 (60%), up to 5 sentences | median 18.2 s, max 20.1 s |
| PC audio, 5 min | 18 | 81 units | 15 (83%), up to 5 | median 19.2 s, max 20.0 s |
| Josh reading the PC-test script, 6 min | 22 | 28 units | 12 (55%), up to 5 | median 11.4 s, max 20.0 s |

A unit is one Chinese character or one English word.

**The same text, one sentence at a time:**

| Recording | Sentences | Median width | Wider than 40 | Of those, with a comma | Translation could come sooner by |
|---|---|---|---|---|---|
| PC audio, 6 min | 36 | 31 | 8 (22%) | 7 | median 7.0 s, max 14.9 s |
| PC audio, 5 min | 53 | 20 | 6 (11%) | 6 | median 8.7 s, max 18.8 s |
| Josh reading the script | 44 | 20 | 5 (11%) | 5 | median 7.5 s, max 16.9 s |

Width counts a Chinese character as 1 and an English word as 2, so 40 is
about 40 Chinese characters or 20 English words: about two lines in the
window. "Sooner" is the time from a sentence's end mark first showing to the
end of today's final that held it.

**The recognizer never takes back text it has shown:** in 1,459 partial
updates across the three recordings, each one only added to the end of the
last. So a sentence is fixed the moment its end mark appears, just as a final
is.

### Requirements

1. **A line ends at each sentence end** -- 。？！ and . ? ! -- the moment the
   end mark appears in the streaming text, not when the speaker pauses. The
   words after it start the next line. An English period counts only before
   a space or at the end, so 3.5 stays whole (an abbreviation such as "e.g."
   can still end a line early; recognized speech rarely writes one).
2. **A long sentence is split at a comma.** A comma (，, 、；; ：:) splits
   it at once when the part before it is wider than 30 (added 2026-12-14,
   see [the early comma cut](#the-early-comma-cut-2026-12-14)). Otherwise,
   when a sentence grows wider than 40, it is split at its last comma that
   keeps the first part within 40; the rest goes on, split again the same
   way if needed.
3. **Each line is a final:** translated on its own, checked by the echo guard
   and the repeated-word cleanup on its own, and saved on its own -- one TXT
   line and one SRT cue per line, each with its own start and end times.
4. **Both sources:** PC audio and the microphone.
5. **The words never change:** splitting only decides where a line ends. It
   never drops, adds or changes a word, and each end mark stays with its
   sentence. Joined back together, the lines give exactly today's text.
6. **Nothing else changes:** the model, its accuracy and speed, the pause
   rules, the window layout and the settings.

### Who and where

Everyone who uses the tool, on every PC: the change is in how the
recognizer's text is cut into lines, so it costs no measurable CPU or memory.

**Cost:** Microsoft's free tier counts characters, which stay the same. A
paid AI provider gets more, shorter requests (about 2-3 times as many on PC
audio), and each request carries its instruction text, so paid AI
translation costs somewhat more per minute.

### Success criteria

Each has a correct value that can be stated in advance; all but the last are
checked by tests in seconds.

1. Partials growing into "A。B" close the line "A。" the moment "。" appears;
   "B" starts the next line.
2. A sentence 50 wide, with commas at widths 25 and 35, splits after the
   comma at 35; the rest becomes its own line.
3. On the three PC-test recordings: no line holds two sentences, no line
   is wider than 40 unless it is one sentence with no comma, and no line
   holds a comma past 30 (added 2026-12-14).
4. Joined back together, the lines of each recording give exactly the text
   of today's finals.
5. Each translation request carries one line only, and no text that may
   still change is ever translated (TR1).
6. SRT cues stay numbered without gaps and last at least 1 s (TF rules), and
   every cue's times fall inside the session.
7. **J-check (Josh):** a session with a video reads one sentence at a time,
   and translations appear sooner.

*Result (2026-12-11):* criteria 1-6 pass in the test suite (3 and 4 on every
PC-test recording of a minute or more). Josh's live check passed: one
sentence per line, long ones split at a comma, no word lost or doubled, and
translations mostly sooner. The ones still slow were Microsoft's own replies:
about 1 in 8 takes 2-7 s, measured with made-up sentences. That is parked as
its own task.

### Open points (Claude's defaults; change any at review)

1. **A long sentence with no comma** stays whole until it ends (or the
   recognizer's 20 s limit). It is rare: 1 in 133 sentences. The other
   choice is a hard cut at a word boundary, which can break a phrase and its
   translation.
2. **Saved files follow the same lines** as the window, so the transcript
   matches what was seen.
3. **No on/off setting:** one sentence per line is simply how the tool works.
4. **The glossary** says a final is "closed when the speaker pauses"; lines
   would now also close at a sentence end. Instruction files are read-only,
   so on confirmation this is recorded in `MEMORY.md` as a decision.

### Out of scope

- Joining very short sentences ("好。", "Yes.") to the next line.
- Changing the recognizer's pause rules or model.
- Languages beyond the pair; word-by-word (karaoke) timing (B6).

## Product requirements (PRD)

**Status: confirmed by Josh, 2026-12-11.**

**Approach (Josh, 2026-12-11):** a small wrapper after the engine. The
alternative, splitting inside the recognizer's `SentenceTracker` with
per-token times, would need the split logic twice: the second shortlisted
model gets its punctuation only after its line has closed
(`PunctuatedEngine`). A blind second opinion picked the wrapper; Claude
first picked the tracker, then agreed after checking that fact. Resetting
the recognizer at each sentence end was ruled out: it restarts the pause
and 20 s rules, which requirement 6 keeps.

### Features

1. **Where to cut** (`pipeline/sentence_lines.py`, a pure function): given an
   open line's text, the places it ends.
   - Chinese 。？！ and English ? ! end a sentence at once.
   - An English period ends one only once a space follows it, or when the
     engine closes the line: a "." at the end of the text may still grow
     into "3.5".
   - A comma (，、；： at once; English , ; : only before a space, so 1,000
     stays whole) cuts at once when the part before it is wider than 30.
     Otherwise, a sentence wider than 40 is cut after its last comma that
     keeps the first part within 40. Width: a Chinese character 1, an
     English word or number 2.
2. **`SentenceLines`**, in the same module: wraps any engine and keeps its
   `accept` and `finish`.
   - It remembers how much of the open utterance it has already closed. On
     each partial it gives a final for each newly finished piece, then a
     partial holding only the rest. When the engine's own final comes, the
     rest is cut the same way and every piece becomes a final.
   - **Times:** a piece ends at the end of the first partial that showed its
     cut (a partial's end is the newest word's time), at most one 0.48 s
     chunk late, as the recognizer's own word times already run. The next
     piece starts at the end of the last partial that did not yet hold its
     first character (RE8); when the line's first partial already holds it,
     no partial bounds it, and it starts with the piece before it, so starts
     never go back. For an engine that gives finals only, or a final
     punctuated afterwards, the final's time is shared out by width.
   - **The open partial carries its own piece's start**, so spoken order
     (TF5) never holds saved lines back for the whole utterance.
   - **Fixed text only (TR1):** pieces are closed early only while each new
     partial begins with the text already closed. If one does not, early
     closing stops for that utterance and its rest closes with the engine's
     final; no word is lost or repeated either way. If the final rewords the
     closed text too, the pieces sent stay as they are, and the rest starts
     after as many words as they hold -- each Chinese character and each
     English word or number one word -- leaving out the marks after them
     (RE8, 2026-12-13), so no reworded stretch is sent twice.
3. **`StreamWorker` wraps its engine** with `SentenceLines`, so every session
   (window and command line) gets one-sentence lines, before the
   repeated-word cleanup. Lines are still made while a stream falls behind
   (RE7): only partials are dropped then, as today.
4. **Nothing else changes in code:** the recognizer, `SentenceTracker`, the
   coordinator, the echo guard, the translator, the transcript and SRT
   writers and the window take finals as they do now. The PC test
   (`pctest`) builds its engines directly and stays unwrapped.

### Affected milestones and rules

- **M3 (pipeline):** `stream_worker.py` wraps the engine; the data flow
  diagram gets the new step.
- **M5 (window and files):** shorter lines in the window, the transcript and
  the SRT file. A sentence shorter than 1 s keeps TF4's 1 s cue, which may
  overlap the next cue, as short finals already can.
- **TR1:** a closed piece is fixed text (measured append-only, and guarded).
- **CA6, echo guard:** it joins recent PC lines before comparing, so a long
  echo still matches across cut lines. Two things change: a short microphone
  reply now meets more short PC lines it could match whole, and earlier
  sentences of a long passage leave the 5 s window sooner. Re-run the
  echo-guard evaluation on the speakers-on recording it was tuned on (M3);
  Josh decides any change to its values. *Result (2026-12-11):* at 0.8 it
  missed 2 of 32 echoes; Josh lowered the similarity to 0.6, which drops
  all 32 and no line of Josh's ([pc-test-report.md](pc-test-report.md)).
- **Glossary:** a final "closed when the speaker pauses" now also closes at a
  sentence end; recorded in `MEMORY.md` Decision Memory (instruction files
  are read-only).
- **PC-test impact: none.** Recognition is untouched, so RE4 is not re-run.
- **Translation:** about 2-3 times as many requests on PC audio, about one
  every 10 s in the evidence; the queue's 3 workers and 10 s limit handle it.

### Tests start from

Every value below is stated before the code exists.

- **Where to cut:** a table of texts and their cuts -- "A。B" cuts after 。;
  "Hello. World" after "Hello."; "Hello." at the end of a partial does not
  cut, but does at the engine's final; "3.5" and "1,000" never cut; a
  sentence 50 wide with commas at 25 and 35 cuts after 35; 50 wide with no
  comma does not cut.
- **SentenceLines with a scripted engine:** partials "A" (0.5-1.0 s) then
  "A。B" (0.5-1.5 s) give the final "A。" (0.5-1.5 s), then the partial "B"
  starting at 1.0 s, where "A" ended. Starts never go back; every end is at or after its
  start; joined, the finals equal the engine's final text.
- **A partial that changes closed text:** early closing stops; no word lost
  or doubled. A final that rewords "Hello there." as "Hi there. We go."
  leaves "Hello there." as sent and gives "We go.", never "go."
- **StreamWorker:** a fake engine's two-sentence partial reaches the queue as
  one final plus one partial.
- **Echo guard:** a microphone echo spanning two PC lines is still dropped.
- **Model tests** (skipped when the data folder is missing, like the
  repeated-word ones): the public test WAV (`tests/fixtures/zh_en_librivox.wav`)
  and the three PC-test recordings give no line with two sentences, none
  wider than 40 unless it has no comma, none holding a comma past 30, and
  joined text equal to today's finals -- asserted, never printed (B1).

## The on/off switch (Settings Contract row 17)

**Status: confirmed by Josh, 2026-12-12**, after their live use: with music,
the cuts fall inside song phrases. The switch is on by default.

- **Off:** the engine's own lines pass unchanged. A line ends at the
  recognizer's pause, after 1.2 s of silence or at 20 s at most
  (sherpa-onnx 2.0.4 defaults, read from the installed library).
- **Where:** Settings, Sources, Recognition, with a note that it is better
  off for music; and the tray menu. Both always show the same state.
- **When (Josh's choice):** at once, at the end of the line in progress.
  Inside a line, the engine's text still holds the sentences already sent
  as finals, so switching there would double or drop words. The
  alternative, from the next session, was simpler but needs Stop and Start
  when music begins.
- **Tests:** off, each line is the engine's own, words and times; switched
  either way mid-line, that line ends as it began and the next follows the
  new choice; switched between lines, the very next line follows it; a
  session reads it at Start, a switch reaches its running streams, and a
  source joining later follows the switch as it is then; the tray and the
  settings window take one path and show the same state.

## The early comma cut (2026-12-14)

**Status: confirmed by Josh, 2026-12-14**, after a measured run. It is a
change to RE8, which still says the cut waits until the sentence is wider
than 40; the instruction files are read-only to agents, so the change is
recorded in `MEMORY.md` and proposed to the instructions manager
([instruction-file-proposals-2026-12-14.md](instruction-file-proposals-2026-12-14.md)).

- **The rule:** a comma cuts its sentence the moment it appears when the
  part before it is wider than 30 -- a Chinese character 1, an English word
  or number 2, as before. That includes a comma after a stretch wider than
  40 with no comma, which used to stay whole until its sentence ended. The
  40 rule stays as the fallback: a sentence that passes 40 with no comma
  past 30 is still cut at its last comma within 40.
- **Why:** a comma piece used to close only once its sentence passed 40,
  so its translation waited for whatever was spoken between the comma and
  the 41st unit. In one of the two PC-test videos the median sentence is
  31 wide (Evidence above), so long sentences are common in talks.
- **Measured** on this PC, with the public test slice through a 10-minute
  session, translation off ([test_report.md](test_report.md)): comma lines
  reached the screen a median of 2.19 s after their last word instead of
  3.73 s (54% within 2.2 s instead of 10%), with 13 comma lines in 10
  minutes instead of 10. The final-line share moved from 84% to 85%, within
  two runs' difference: most late lines end at a sentence end, which this
  rule does not touch.
- **The cost:** a few more sentences are split, each piece translated
  without the rest of its sentence. A piece wider than 30 is a whole clause
  (15 or more English words or 30 or more Chinese characters), so Josh
  judged the translation no worse.
- **Tests:** a comma past 30 cuts at once, and one at exactly 30 waits; a
  comma after a stretch wider than 40 cuts there; an English comma waits
  for its space; the wrapper closes the piece in the partial where the
  comma appears; a cut never moves as the text grows; and the model tests
  find no line holding a comma past 30.
