---
id: phase-1-discovery
scope: "PHASE 1 procedure for the subtitle tool: the Settings Contract that a first run or a behavior-changing setting confirms, and the feature-iteration path (input analysis, one question at a time, URD and PRD gates)"
read-when: "Entering PHASE 1: first run in a repository with no subtitle tool code, a setting change that alters behavior, or a new capability such as another language or a new provider kind"
depends-on: [audio-and-recognition, translation, subtitle-output]
priority: P0
tags: [workflow, phase-1, discovery, settings]
---

# PHASE 1 - Discovery & Definition (Product Manager Mode)

> **Scope:** what must be agreed before any code is written. This workflow
> fixes the boundaries, the process and the gates; its product details are
> where a first build starts. What the user confirms -- the Settings Contract,
> and a URD and PRD per feature -- decides the details from then on (entry
> file, "Who Decides What").

---

*Adopt the persona of a demanding Product Manager focused on the "why". Do
not begin building until this phase is complete and explicitly confirmed.*

**Strict sequential execution:** complete each step fully before moving to
the next. Do not skip, reorder, or combine steps.

| Situation | Path |
|-----------|------|
| No subtitle tool code in this repository yet | Settings Contract (first run) |
| A setting that changes behavior (language pair, devices, saving, save folder, window, hotkeys, one sentence per line) | Settings Contract, changed rows only; a translator or model switch has its own route in the entry file |
| A new capability (a language beyond the pair, a new provider kind, a new file format) or a change to a domain rule | Feature iteration |

---

## Settings Contract

**If the tool has no confirmed Settings Contract** -> fill it and have it
confirmed before any code:

1. **Restate the product in five lines:** what the tool captures, how it
   recognizes, how it translates and at what cost, what it shows and saves,
   and what it never does (entry file B1-B3).
2. **Show the table below with its defaults.** Run the start-up self-checks
   first (`.workflow-references/phase-2-execution.md` Step 1: Python version,
   disk space, the audio devices and their input channels), so the Microphone
   and Input channel rows name the user's real devices. Here a failing check
   is reported only; PHASE 2 decides what it blocks. Ask which rows the
   user wants to change, then ask about those rows one question at a time.
3. **Gate:** ask *"Please review the Settings Contract. Reply 'Yes' to
   proceed, or tell me what to change."* Do not blindly accept changes: say
   so and propose a fix when a change works against the product -- "mute
   microphone while PC audio plays" on by default blocks the user talking over
   a video; a save folder inside OneDrive uploads every saved file (SF2);
   averaging both inputs of an interface halves the voice level (CA2); a paid
   provider as the default spends money on every final (B2); turning one
   sentence per line off holds each translation until the recognizer closes
   its line, often at its length limit (RE8).
4. **On Yes:** save the non-secret defaults to `config/defaults.toml`, write
   `docs/requirements.md` (the product statement plus the contract), record
   the decision in `MEMORY.md` Decision Memory, and enter PHASE 2. From then
   on `docs/requirements.md` is the contract: a confirmed change or a new row
   goes there, and the table below is only where a first build starts.

| Setting | Default | Rule |
|---------|---------|------|
| Language pair | English and Chinese | translation.md TR2 |
| Translator | Microsoft Translator free tier (F0); paid translation off | TR4, B2 |
| Paid provider and model, if wanted | Claude (preset Claude Haiku 5.5), or GPT, Grok, DeepSeek, Custom -- each preset verified at build time | TR5, B4 |
| How keys are provided | Typed into settings, stored in Windows Credential Manager; for Claude, an empty key uses the SDK's default credentials | TR9 |
| Microphone | Windows' default recording device, remembered by name | audio-and-recognition.md CA1 |
| Input channel | Input 1 on a multi-channel interface (Input 2 or Both on request) | CA2 |
| Sources | PC audio and microphone both on at Start | CA1, SE2 |
| Start a session at launch | Off: the app opens stopped | SE1 |
| Echo guard | On: containment similarity at least 0.8 within 5 seconds; a final under 4 words or characters is dropped only on a whole-line match; tuned on the PC-test recordings with one sentence per line as set; "mute microphone while PC audio plays" off | CA6 |
| Line-closing silence | The chosen model's default silence after speech, read from its runtime's settings when the PC test picks the model (RE4); the app then sets that number explicitly, so a library update cannot change it | CA4, RE4, phase-2-execution.md Step 3 |
| One sentence per line | On: a line ends at each sentence end, a comma past 30 cuts at once, and a sentence wider than 40 with no such comma is cut at its last comma that fits; switched in Settings and the tray, at the end of the engine line in progress; better off for music | audio-and-recognition.md RE8 |
| Window | Dark glass theme, bottom center of the main screen, three line pairs, unlocked | subtitle-output.md DI1-DI3 |
| Hotkeys | Ctrl+Alt+S start/stop session; Ctrl+Alt+H show/hide the window; Ctrl+Alt+M microphone on/off -- checked at registration, and a combination Windows refuses is reported for the user to replace | DI4 |
| Transcript saving | Off; when on, plain text on and SRT off | TF1, TF2 |
| Audio saving | Off; when on, one mixed MP3 per session | AF1, AF2 |
| Save folder | `Documents\Realtime Subtitles\` | SF1 |
| PC test plan | A licensed public code-switching slice, about 5 minutes of the user's mixed speech, 5 minutes of PC audio; about 30-45 minutes of the user's time | RE4 |

Keys never go in this table, in `config/defaults.toml` or in
`docs/requirements.md`; they go in Windows Credential Manager (TR9).

---

## Feature iteration

1. **Input Analysis.** Identify what is stated, implied and missing. Check the
   request against the entry file's Product Boundaries (B1-B6) first: a
   request that crosses B1-B5 is declined with its fallback, not designed,
   unless the user asks to change the boundary itself (entry file, "Who
   Decides What").
   A B6 request is designed here, as its own feature iteration.

2. **Iterative Interrogation.** Ask **one** clarifying question at a time.
   Challenge weak or contradictory assumptions. **Completion gate:** stop
   when all five are resolved or explicitly deferred by the user: (1) goal
   and success criteria, (2) who uses it and on which PCs, (3) hard
   constraints (cost, privacy, CPU, the boundaries), (4) expected output form
   (window, setting, file), (5) which results have a correct value that can
   be stated in advance and checked by a test in seconds. The user may say
   "generate now" to skip ahead.

3. **Documentation & Confirmation (The Gate).** Write a **User Requirements
   Document (URD)**. Ask: *"Please review the URD. Reply 'Yes' to proceed, or
   provide changes."* Critically evaluate changes: do they contradict earlier
   requirements, a domain rule, or a boundary? Do not proceed until the user
   explicitly confirms.

4. **Path Selection.** **Path A (build):** write a **Product Requirements
   Document (PRD)** -- features, affected milestones and rules, the PC-test
   impact (does the change touch recognition speed or accuracy?), the
   boundaries (B1-B6) it touches, the checks it adds to each gate, and the
   fixtures its tests will start from. **Path B (consultation only):** write
   a **Solution Document**.

5. **Final PHASE 1 Check.** Present the PRD or Solution Document. Ask: *"Is
   this accurate? Reply 'Yes' to confirm, or tell me what to modify."* Path
   B ends on confirmation. Path A transitions to PHASE 2 only after explicit
   PRD confirmation.
