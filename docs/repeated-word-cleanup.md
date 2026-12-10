# Repeated-word cleanup

A PHASE 1 feature iteration
(`.workflow-references/phase-1-discovery.md`), started 2026-12-10 after M2.

## User requirements (URD)

**Status: confirmed by Josh, 2026-12-10.**

### The need

Live speech stumbles: a word comes out twice (很很忙, "the the court"), a
phrase starts over (我们我们的), or a filler sound slips in (呃, "um"). The
recognizer writes every stumble as it hears it, and the translator then
translates it too: 很很忙 becomes "very very busy". Josh wants subtitles that
read the way the speaker meant.

### Evidence (2026-12-10, this PC, the chosen model X-ASR)

| Source | Stumble repeats | Filler sounds | What it shows |
|---|---|---|---|
| Josh reading the PC-test script (5.5 min) | 3; X-ASR wrote 2 of them | none | The script also has 4 real doubled words (看看, 谢谢, 对对对). A careless rule would break more words than it fixes |
| Josh's PC audio (5 min) | 0.4 a minute in X-ASR's output | 2 | Produced audio (videos, talks) stumbles little |
| ASCEND slice, free conversation (5 min, public) | 3.0 a minute in the transcripts; X-ASR writes 3.4 a minute | X-ASR writes 呃 4 times and "uh" once | Free talk, on the microphone or a call, is where cleanup pays off |

Josh's text is not shown here or anywhere outside the data folder; only the
counts are (B1).

### Requirements

1. **What is cut:**
   - a chunk of 2 to 4 words said twice in a row: one copy goes
     (我们我们的 becomes 我们的; "I think I think" becomes "I think");
   - a small word doubled in a row, from a fixed list of words nobody doubles
     on purpose (的的, 很很, 我我, "the the", "to to"): one copy goes;
   - the pure filler sounds 呃, "um", "uh", "er" and "erm".

   Punctuation between the copies does not hide a repeat: 我们，我们的
   becomes 我们的.
2. **What is never cut.** When unsure, the rule keeps the words:
   - real doubled words: 看看, 谢谢, 慢慢, 天天, 妈妈, 高高的. Any doubled
     Chinese character that is not on the small-word list stays;
   - doubled-pair words (AABB): 的的确确, 高高兴兴, 清清楚楚;
   - doubled two-character verbs (ABAB): 讨论讨论, 研究研究, 了解了解
     (amended 2026-12-10 with Josh's approval);
   - deliberate repeats: 对对对, 好的好的, 没事没事, 是是是, "bye bye",
     "no no no", "very very";
   - sounds that carry meaning: 嗯 ("yes"), 啊 (好啊), 哦 ("oh, I see");
   - a content word doubled by a stumble ("topic topic", 高高三). This is a
     known gap, accepted so that real words are never damaged.
3. **Where it applies:** every line from both sources, partial and final, is
   cleaned once, as it leaves the recognizer. The window, the translator and
   the saved transcript all get the same cleaned text. A line that is
   nothing but a filler (呃) is not shown, translated or saved.
4. **Setting:** "Clean up repeats and fillers", on by default, for PC audio
   and the microphone alike. Off means word for word everywhere.
5. **Limits:** it runs on the PC with no model, is free, and adds no
   noticeable CPU or memory. The recognizer itself is untouched, so the PC
   test result stands.

### Who and where

Josh and the friends who install the app, on their own Windows PCs. Nothing
extra to install; it works offline.

### Success criteria

- **Examples** (A-check: a unit test that runs in seconds). Each input gives
  exactly this output:

  | Input | Output |
  |---|---|
  | 我很很忙 | 我很忙 |
  | 在美国的的 graduate school | 在美国的 graduate school |
  | 我们我们的 department | 我们的 department |
  | 我们，我们的 department | 我们的 department |
  | the the court | the court |
  | I think I think it's fine | I think it's fine |
  | 呃，我觉得可以 | 我觉得可以 |
  | um so we start | so we start |
  | 打开看看 | 打开看看 |
  | 谢谢你 | 谢谢你 |
  | 对对对 | 对对对 |
  | 好的好的 | 好的好的 |
  | 的的确确 | 的的确确 |
  | 高高的个子 | 高高的个子 |
  | 嗯，可以 | 嗯，可以 |
  | very very good | very very good |
  | 呃 | (no line) |

- **Real speech** (A-check, counts only):
  - on X-ASR's output of Josh's reading, no word Josh said once is removed,
    and the 3 real doubled words X-ASR wrote survive;
  - on X-ASR's output of the public slice, every cut matches a stumble or
    filler in the public transcript, with no wrong cuts.
- **Cost** (A-check): cleaning one line takes under 1 millisecond.

### Out of scope

- **Restarts and self-corrections** ("我们明天，我们后天去" meaning
  "我们后天去"). A rule on the PC cannot do this safely; only an AI model
  could.
- **Changing the recognizer** or how it is chosen.

## Product requirements (PRD)

**Status: confirmed by Josh, 2026-12-10**, then amended the same day with
Josh's approval: Chinese-only chunks are cut only after a stumble starter,
so doubled two-character verbs (讨论讨论) stay. Path A: build.

### Features

1. **The cleaner:** `src/realtime_subtitles/pipeline/stumbles.py`, one pure
   function, `remove_stumbles(text) -> str`. It keeps no state, reads no
   files and uses no model.
   - **Tokens** are the PC test's units: a Chinese character, or an English
     word (letters, digits, apostrophes). Punctuation and spaces between two
     copies do not hide a repeat, and letter case is ignored when comparing.
   - **Filler sounds** are whole tokens: 呃, and "um", "umm", "uh", "uhh",
     "uhm", "er", "erm" in any case except all capitals ("ER" is a word).
     Each goes, with the punctuation and space right after it.
   - **A repeated chunk** is 2 to 4 tokens followed at once by the same
     tokens. The later copy goes, with the punctuation before it; three
     copies become one. A chunk on list D is kept. A chunk of Chinese
     characters only is cut only when it starts with a word on list P or
     is on list L: doubled two-character verbs (讨论讨论) are deliberate.
   - **A doubled small word** is a token on list S followed at once by
     itself. The later copy goes, except when it starts a doubled-pair word,
     that is, when the next two tokens are also a doubled pair (的的确确).
2. **The word lists.** They start as below. Changing them is a code change,
   made together with its test.
   - **S, Chinese:** 的 了 很 我 你 他 她 它 就 在 和 也 都 这 那 把 被 给
     跟 还 但 要 会 有 让 从 到 而
   - **S, English:** the, a, an, I, to, of, and, in, on, at, for, with,
     it, we, you, he, she, they, our, your, their, his, but, or, if, this
   - **Left off S on purpose**, because people double them deliberately: 是
     不 对 好 一 个 来 看 想 说 试 等 走 天 年 人 家 常 刚 慢; and in English
     "is", "that", "had", "my", "so", "no", "very", "really", "do"
   - **D, deliberate chunks:** 好的 对的 是的 没事 没关系 可以 谢谢 不用 不是
     不行 哈哈 好吧 来吧 走吧; "thank you", "excuse me", "come on", "oh no"
   - **P, stumble starters** (a Chinese-only chunk starting with one of
     these may be cut): 我 你 他 她 它 这 那 就
   - **L, linking words** (cut when doubled): 然后 所以 因为 但是 可是 不过
     其实 如果
3. **Where it runs:** in the stream worker (M3), on the text of every
   partial and final, before the event leaves the worker, while the setting
   is on. A final left empty is dropped: it is not shown, translated or
   saved. The engine (RE1) still produces the text as heard, and the PC test
   keeps scoring that.
4. **The setting:** `config/defaults.toml` gets
   `[cleanup] repeats_and_fillers = true`, and the Settings Contract in
   `docs/requirements.md` gets row 16, "Clean up repeats and fillers: on,
   both sources". The settings window's checkbox arrives with M5.

### Affected milestones and rules

| Where | Change |
|---|---|
| Now, on `feature/repeated-word-cleanup` | The cleaner and its tests, the default, the contract row, the docs |
| M3, live pipeline | The stream worker calls the cleaner while the setting is on. Gate addition: a scripted engine's final 我很很忙 reaches the coordinator as 我很忙 with the setting on and unchanged with it off, and an all-filler final never reaches it |
| M4, translation | Nothing new to build. TR1 still sends finals only, now cleaned; TR3's direction count runs on the cleaned text |
| M5, window, settings and files | The checkbox. The transcript already gets cleaned text from M3's placement |
| CA6, echo guard | Compares cleaned microphone finals with cleaned PC text: both sides go through the same rule |
| B1 | Nothing leaves the PC; logs carry no subtitle text |
| PC test (RE4, RE6) | No impact. The recognizer is untouched, and speed and accuracy are measured on its text as heard |

### Tests start from

- **The URD's 17 examples**, as one table test, seen failing first:
  `tests/pipeline/test_stumbles.py`.
- **Edge rows from the lists:**

  | Input | Output |
  |---|---|
  | 我我我觉得 | 我觉得 |
  | 的的的 | 的 |
  | 我们我们我们的 | 我们的 |
  | The the court | The court |
  | Um, so we start | so we start |
  | go to the ER | go to the ER |
  | 是是是 | 是是是 |
  | 不不不 | 不不不 |
  | 一一 | 一一 |
  | 谢谢谢谢 | 谢谢谢谢 |
  | 我们讨论讨论 | 我们讨论讨论 |
  | 很好很好 | 很好很好 |
  | 然后然后 | 然后 |
  | 这个，这个问题 | 这个问题 |
- **The public slice** (a permanent test, skipped when the slice or model is
  missing). X-ASR's text of the slice, decoded once and shared with
  `test_chosen_model.py`, and the public transcript both go through the
  rule. A cut is wrong when it removes a word that X-ASR got right and the
  transcript's matching word is not cut too. The test expects no wrong
  cuts.
- **Josh's reading** gets the same check against the marked script. It runs
  once, on this PC, and the counts are recorded here; the recording never
  leaves the data folder.
- **Cost:** timed over the slice's finals, under 1 millisecond a line.

## Results (2026-12-10)

- **Examples:** all 31 rows (the URD's 17 and the PRD's 14) pass
  ([`test_stumbles.py`](../tests/pipeline/test_stumbles.py)). With a cleaner
  that changes nothing, the 16 rows that need a cut fail.
- **The public slice:** the rule cut 14 words from X-ASR's text: 9 words in 6
  stumble repeats (很很忙, 就就, 我们我们, 就是就是, 会会, 这个这个) and 5 filler
  sounds (呃, "uh"). A J-check by Claude found all 14 right. The known gaps
  stayed in, as designed: "topic topic", "too too many", 不会不会, 高高三.
  The permanent test finds no wrong cuts. It cleans the transcript with the
  same rule, so it cannot catch a word list that is too broad; the example
  table's rows that must stay, and the reading check below, guard that.
- **Josh's reading** (counts only, judged by Josh's own marks): 4 cuts.
  Three were stumbles Josh made; one was a repeat X-ASR wrote where the
  script has the word once. No word Josh said once was removed, and the 3
  real doubled words X-ASR wrote (from 看看, 谢谢, 对对对) all survived.
- **Cost:** under 1 millisecond a line, timed over the slice's finals.
