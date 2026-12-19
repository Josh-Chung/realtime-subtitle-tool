# Data flow diagram

How sound becomes subtitles, and where each piece of data may go. This is a
**living document** (`phase-2-execution.md` Step 1): update it in the same
change whenever a stream, a thread, a state transition or a threshold
changes. Rule IDs point to `.workflow-references/`.

Architecture decisions behind it (MEMORY.md Decision Memory, 2026-12-09):
threads in one process, a Qt-free core, and a thin Qt adapter on the GUI
thread.

## Streams, threads and data

Each box with a dashed border is one thread. Audio never crosses the
**network boundary**; only final subtitle text does (B1), and the text of a
lookup (below). A capture thread
never uses audio callbacks and never waits inside a read: it takes the frames
already there, or sleeps 10 ms, because WASAPI loopback delivers nothing while
nothing plays (`audio/capture.py`).

```mermaid
flowchart LR
    subgraph DEV["Windows audio devices (read-only, shared mode, CA3)"]
        OUT["Default output device"]
        MIC["Chosen microphone"]
    end

    subgraph CAP_PC["Capture thread: PC audio"]
        LB["WASAPI loopback, reads without callbacks; silence while no device is open"]
        WD["Silence watchdog (CA4)"]
        CV1["To 16 kHz mono"]
    end

    subgraph CAP_MIC["Capture thread: microphone"]
        RD["Reads without callbacks; silence while no device is open"]
        CH["Input channel: 1, 2 or both (CA2)"]
        CV2["To 16 kHz mono"]
    end

    subgraph MON["Device monitor thread (CA5)"]
        WATCH["Core Audio, read-only: defaults and active devices, every 1 s"]
    end

    HOST[("PortAudio, one instance: restarted on a change, streams closed first")]

    Q1[["PC audio queue (backlog, RE7)"]]
    Q2[["Microphone audio queue (backlog, RE7)"]]

    subgraph REC_PC["Recognizer thread: PC audio"]
        E1["Engine interface (RE1)"]
        SL1["One sentence per line: cut at each sentence end, a long one at a comma"]
        CL1["Cleanup: repeats and fillers (on by default)"]
    end

    subgraph REC_MIC["Recognizer thread: microphone"]
        E2["Engine interface (RE1)"]
        SL2["One sentence per line: cut at each sentence end, a long one at a comma"]
        CL2["Cleanup: repeats and fillers (on by default)"]
    end

    MODEL[("X-ASR model, loaded once (M2 decision); each stream keeps its own state")]
    MODEL -.-> E1
    MODEL -.-> E2
    HF[("Hugging Face: the speech model's files at the pinned revision, downloaded once (PK3)")]
    HF -. "download thread: each file SHA-256 checked before it is used (RE5)" .-> MODEL

    subgraph TMP["Test my PC (RE6): a hidden child process, started from its window"]
        SLICE[("Public test slice in the data folder: six minutes of English and Chinese speech")]
        RUN["The slice played as both sources: 2 threads, then 1, then one source; no device opened"]
        RES[("pc-test results in the data folder: numbers only")]
    end
    GH[("GitHub release test-slice-1: the test slice's files, downloaded once")]
    GH -. "each file SHA-256 checked before it is used" .-> SLICE
    MODEL -.-> RUN
    SLICE --> RUN --> RES

    subgraph COORD["Coordinator thread"]
        EG{"Echo guard (CA6): microphone finals only; with mute on, also a microphone line spoken over PC speech"}
        CLK["Session clock (SE2)"]
        STORE["Subtitle store"]
        DIR["Direction rule (TR3) and the last three finals as context (TR5)"]
        ORD["Spoken order (TF5): a line waits for every line spoken before it, and for an open sentence on either source that started earlier"]
        TXT["Transcript file: TXT / SRT (TF1-TF4), in the save folder; in the default folder when it is missing or lost (SF1, SF3)"]
    end

    subgraph TRQ["Translator: a pool of 3 worker threads"]
        TQ[["Finals queue"]]
        QU["Quota (TR7) and retries (TR8): 10 s per line, at most 3 attempts of up to 5 s"]
    end

    KEYS[("Windows Credential Manager: one key per provider (TR9)")]
    USE[("usage.json in %APPDATA%: counts only (TR7)")]

    subgraph NET["Network boundary: final text only (B1)"]
        MS["Microsoft Translator (default, TR4)"]
        CL["Claude connector (opt-in, TR5)"]
        OA["OpenAI-compatible connector (opt-in, TR5)"]
    end

    subgraph AFT["Audio file thread: every 0.5 s, 1 s behind the session clock"]
        MIX["Mixer: silence where no source delivered (AF3); each source at its own level, and a look-ahead limiter turns down only a peak that would pass about -0.9 dBFS (AF2)"]
        MP3["Audio file: MP3, 32 kbps mono 16 kHz, flushed every 0.5 s (AF1-AF4); stops below 1 GB free (AF5); same folders as the transcript (SF1, SF3)"]
    end

    subgraph GUI["Qt GUI thread"]
        AD["Qt adapter: QTimer drains the UI queue"]
        WIN["Subtitle window, tray, settings"]
    end

    WATCH -. "a change" .-> HOST
    HOST -. "reopen at once" .-> LB
    HOST -. "reopen at once" .-> RD
    OUT --> LB --> WD --> CV1 --> Q1 --> E1
    MIC --> RD --> CH --> CV2 --> Q2 --> E2
    E1 --> SL1 --> CL1 -- "partials and finals" --> STORE
    E2 --> SL2 --> CL2 -- "partials and finals" --> EG
    STORE -. "PC finals and the open PC partial, last 5 s" .-> EG
    EG -- "kept" --> STORE
    EG -. "dropped: never shown, translated or saved" .-> X(("discarded"))
    CLK --> STORE
    STORE -- "finals only (TR1)" --> DIR --> TQ --> QU
    KEYS -. "the chosen provider's key" .-> NET
    QU -- "characters and tokens sent" --> USE
    QU -- "final text" --> MS
    QU -- "final text" --> CL
    QU -- "final text" --> OA
    MS & CL & OA -- "translation line" --> QU
    QU -- "translated or not translated" --> STORE
    STORE -- "partials, finals, translations, status marks" --> AD --> WIN
    STORE -- "finished lines, and each source's open sentence" --> ORD
    ORD -- "finals with their translations, in spoken order (saving on)" --> TXT
    CV1 -- "16 kHz copy (saving on)" --> MIX
    CV2 -- "16 kHz copy (saving on)" --> MIX
    MIX --> MP3
    RUN -. "progress as JSON lines over a UTF-8 pipe; the report, worded in the language the window passed, through a scratch file" .-> WIN
```

What each path carries, and what it never carries:

| Path | Carries | Never carries |
|---|---|---|
| Device to capture thread | Audio, at the device's own format | Any change to the device (CA3) |
| Capture to recognizer | 16 kHz mono audio; what waits in the queue is the backlog. Past 3 s waiting the stream shows "falling behind" and drops partials until under 1 s waits (RE7). While no device is open, silence keeps the stream on the session clock | -- |
| Recognizer to coordinator | Partial and final events: text, source, start and end time, language guess (RE1); each final one sentence, or part of a long sentence cut at a comma (past 30 units at once, or past 40), while that setting is on; a switch applies at the end of the line in progress ([one sentence per line](one-sentence-per-line.md)); the text already cleaned of stumble repeats and fillers while that setting is on, and a final left empty is dropped | -- |
| Coordinator to translator | Finals that passed the echo guard (TR1, CA6) | Partials, echo-dropped or muted finals, audio |
| Translator to network | The final's text; for Claude and the OpenAI-compatible services also the last three finals, marked as context, in the user message and never in the instructions (TR5) | Audio, partials, keys in logs (TR9) |
| Translator to usage file | Characters and tokens per provider per month, the 90% warning flag, the pause date (TR7) | Subtitle text, keys |
| Coordinator to transcript file | Finals with their translation or "not translated" mark, in spoken order: by start time across both sources (TF5) | Partials, echo-dropped or muted finals |
| Capture to mixer | The 16 kHz copies the recognizers hear, silence included, each at its place on the session clock; a stretch no source delivered is silence (AF3); audio more than 1 s late is left out | -- |
| Coordinator to GUI | Everything shown, through one queue the Qt adapter drains | -- |
| Device monitor to PortAudio | "Something changed": the defaults or the set of active devices differ from a second ago | Any change to a device (B3): Core Audio is only read |
| Hugging Face to the models folder | The speech model's files, once, inbound; each request carries only the file's public address and the byte to continue from | Audio, text, keys, anything about the user (B1) |
| GitHub release to the test-sets folder | The public test slice (its WAV, its reference text and its credit), once, inbound, each file SHA-256 checked; each request carries only the file's public address and the byte to continue from | Audio, text, keys, anything about the user (B1) |
| Test my PC to its results and its window | Each run's numbers -- real-time factor, lag, CPU, memory, mixed error rate -- and the advice: a JSON file in the data folder's `pc-test`. To the window: progress as JSON events (the run's threads and sources, then seconds elapsed), and the report through a scratch file the window deletes, its lines worded in the interface language the window passes (`--language`, issue #5) | Any text the recognizer heard; it opens no microphone or speaker |
| Anything to logs and crash reports | Time, source, event kind, device names, error codes (B1) | Subtitle text, keys |

## Lookups (issue #7)

A lookup is text, not audio: the user selects it in another program and
presses the lookup hotkey, and only then does it cross the network boundary,
with any part the user hid kept on the PC ([PRD](selection-translation-prd.md)).
It uses the subtitles' translator settings, key and usage count, through a
translator of its own with one worker, so a lookup never waits behind
subtitle lines and is never their context. One lookup runs at a time; a new
press replaces it.

```mermaid
flowchart LR
    PROG["The program in front: its selected text"]

    subgraph LGUI["Qt GUI thread"]
        HK["Lookup hotkey, Ctrl+Alt+T (DI4)"]
        POP["Popup by the mouse pointer"]
        HIST[("History: the last 100 lookups of this run, in memory only")]
    end

    subgraph LW["Lookup worker thread"]
        UIA["UI Automation read: on a thread of its own, time-limited; nothing copied or pressed"]
        CPY["Read by copying, only as the user allowed: never in a terminal, Kindle or an elevated program"]
        PRIV{"Privacy check (F2): keys, card numbers, ID numbers, passwords"}
        LEN{"Over 2,000 characters?"}
        LDIR["Direction rule (TR3): a tie goes into the interface's language; no context lines"]
        SAVE["Each translation shown, a hidden part as [hidden] (Save lookups on)"]
    end

    CB[("Windows clipboard")]
    CBH[("Clipboard history (Win+V)")]

    subgraph LTR["Lookup translator: 1 worker thread"]
        LQ["Quota (TR7), retries (TR8), pause (B2)"]
    end

    WARM["Keep-warm thread: for 10 minutes after a lookup sent, every 60 s"]
    USE2[("usage.json: the same counts as subtitles (TR7)")]
    LF["Lookups file: lookups_YYYY-MM-DD.txt in the save folder; the default folder when it is missing (SF1, SF3)"]

    subgraph LNET["Network boundary: the selected text only"]
        LPRV["The chosen translator (TR4, TR5)"]
    end

    HK --> UIA
    PROG -. "read-only" .-> UIA
    UIA -- "could not read" --> CPY
    CPY -- "one Ctrl+C" --> PROG
    PROG -- "the copy" --> CB
    CB -- "saved first, then put back" --> CPY
    CPY -. "deletes only its own copy's entry; reads no older one" .-> CBH
    UIA -- "text" --> PRIV
    CPY -- "text" --> PRIV
    PRIV -- "private: hide, send or cancel" --> POP
    PRIV -- "clear, or each hidden part a marker" --> LEN
    LEN -- "over: translate anyway or cancel" --> POP
    LEN --> LDIR --> LQ
    LQ -- "the text, hidden parts as markers" --> LPRV
    LPRV -- "the translation; markers put back on the PC" --> LQ
    LQ -- "characters and tokens sent" --> USE2
    LQ -- "translated or not translated" --> POP
    POP -- "each translation shown" --> HIST
    LQ --> SAVE --> LF
    WARM -. "GET /languages: no key, no text; Microsoft only" .-> LPRV
```

| Path | Carries | Never carries |
|---|---|---|
| Program to the lookup worker | The selected text, through UI Automation's Text pattern | A key press, a clipboard change |
| Lookup worker to the program and the clipboard (reading by copying) | Only after UI Automation could not read and the user allowed copying: one Ctrl+C once every key is released, the user's clipboard saved before and put back after, unless they copied something meanwhile | A fake key release; a copy in a terminal, an editor holding one, Kindle, a program run as administrator or the tool itself |
| Lookup worker to clipboard history | The deletion of the one entry that holds the copied text and was made after the copy began; the entry ids before and after, to tell an entry pushed out of a full history | Any older entry's content; clearing the history |
| Lookup worker to the lookup translator | The text after the privacy check, whole or with each hidden part as a numbered marker; for a private or over-long text, only after the user chose | A part the user hid; context lines; subtitle finals |
| Lookup translator to network | The text; for the AI connectors, under their own lookup instructions, the text in the user message as text, never instructions (TR5) | Audio, keys in logs (TR9) |
| Keep-warm to Microsoft | `GET /languages?api-version=3.0&scope=translation`, every 60 s for 10 minutes after each lookup sent, to keep the connection open | The key, any text; anything while the app is idle; anything to the AI connectors |
| Lookup translator to usage file | Characters and tokens, in the same monthly count as subtitles (TR7) | Lookup text |
| Popup to history | Each translation shown, with hidden parts put back, in memory | Anything on disk |
| Lookup worker to lookups file | While Save lookups is on: the time, the text and its translation, a hidden part as `[hidden]` | Anything while it is off; a lookup that was not translated |
| Anything to logs | Each step's outcome and time, each keep-warm request's too, the program's file name, how many connections the connector has opened | The text, the translation |

## State machines

### Session (SE1-SE3)

```mermaid
stateDiagram-v2
    [*] --> Stopped: app starts (no device held)
    Stopped --> Running: Start (tray, window, hotkey); saving switches read now, clocks begin at zero
    Running --> Running: a saving switch turned off, that file closed at once (one turned on waits for the next session)
    Running --> Running: a source switched off (device let go at once, its sentence kept; the window marks it off) or on (joins the session clock; the mark goes) -- from the tray, the window's PC and Mic buttons, Settings or Ctrl+Alt+M
    Running --> Running: one sentence per line switched (each stream applies it at the end of its line in progress)
    Running --> Stopping: Stop or quit
    Stopping --> Stopped: open sentence made final, translations waited at most 5 s, files closed, devices released
```

### Device, per stream (CA3, CA5)

```mermaid
stateDiagram-v2
    [*] --> Open: session starts
    Open --> Busy: another program holds the device
    Open --> Busy: a read fails (another program changed the format)
    Busy --> Open: retry every 3 s succeeds
    Open --> Disconnected: device unplugged
    Disconnected --> Open: device returns (within about 2 s)
    Open --> Open: Windows default changes, reopened within about 2 s
    Open --> [*]: session stops
    Busy --> [*]: session stops
    Disconnected --> [*]: session stops
```

### Translation of one final (TR7, TR8, SE3)

```mermaid
stateDiagram-v2
    [*] --> Pending: final passes the echo guard
    Pending --> Translated: provider returns the translation line
    Pending --> NotTranslated: 3 attempts failed or timed out, or its 10 s ran out
    Pending --> NotTranslated: key rejected or line refused (no retry)
    Pending --> NotTranslated: quota paused (no request sent)
    Pending --> NotTranslated: Stop, still pending after 5 s
    Translated --> [*]
    NotTranslated --> [*]
```

### Quota, per provider per month (TR7, B2)

Microsoft's free tier has the limit; the AI providers are counted the same
way, without one.

```mermaid
stateDiagram-v2
    [*] --> OK
    OK --> Warned: 90% of the monthly limit used (one notice a month)
    Warned --> Paused: limit reached (403)
    OK --> Paused: limit reached (403)
    Paused --> OK: the check at a session's start translates again
    Paused --> Switched: the user's click in the switch window (B2)
    note right of Paused
        "Paused until about" the 1st of next month: an estimate, as
        Microsoft does not publish its reset rule. While paused, each
        session start sends one short check request, and new finals are
        marked "not translated" at once with no request.
        Original lines continue. Never switches to a paid provider by
        itself (B2): the notice and the tray offer the switch window,
        each paid provider with its estimated cost an hour.
    end note
    note right of Switched
        Microsoft stays paused; the chosen provider translates from
        the next line, in this session too, and is saved for the next.
    end note
```
