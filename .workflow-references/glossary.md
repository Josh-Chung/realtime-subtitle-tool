---
id: glossary
scope: "Controlled vocabulary for the subtitle tool: domain terms (sources, partials and finals, sessions, the PC test, providers and connectors, saved files), workflow terms (check ladder, Settings Contract) and visual terms (tokens, ramps)"
read-when: "Writing code comments, docs, settings labels, notices or reports for the subtitle tool, and when checking that a term is used consistently"
depends-on: []
priority: P1
tags: [vocabulary, consistency, ai-readability]
---

# Controlled Vocabulary (Glossary)

> **Scope:** canonical terms for this project. Use these exact terms in code
> comments, docs, settings labels, notices and reports. When a review checks
> for synonym drift, this is the reference. These terms, and the labels the
> rules quote ("REC", "Mic off"), are the English interface's wording; an
> interface in another language shows the wording the user approved for each.
> A term a later feature adds lives in the project's own documents.

---

## Domain terms

| Canonical term | Meaning | Do NOT use instead |
|---------------|---------|-------------------|
| subtitle | One line pair shown in the window: the original line plus its translation line. "Caption" appears only inside the product name "Live Captions" | caption, overlay text |
| original line | The recognized text, in the language it was spoken | source text, transcript line |
| translation line | The original line translated into the other language of the pair | subtitle (when only the translation is meant), gloss |
| source | PC audio or the microphone -- where a line came from. A cited reference is "its source and date", and the language a line was spoken in is the "source language"; both are always qualified | channel, input (unqualified) |
| source switch | The on/off control for one source (CA1): in the tray, in Settings, on the window, and the microphone's hotkey | mute (when a source is switched off: its device is released) |
| PC audio | Everything the PC plays, captured by WASAPI loopback of the default output device; "PC" is only its short label, on the source mark and the window's source switch | system audio, desktop audio, speaker audio |
| microphone | The recording device the user picked by name; "Mic" is only its short label, on the source mark ("[Mic]" in saved files), the window's source switch and the "Mic off" mark | mic (in prose), input device (unqualified) |
| stream | The capture and recognition path of one source; there are two, independent | pipeline (for one source), feed |
| input channel | Which input of a multi-channel interface feeds the microphone stream: Input 1, Input 2, or Both | track, input (unqualified) |
| partial | Recognized text that may still change while the speaker talks; never translated or saved | interim result, hypothesis, draft line |
| final | The fixed text of one line, closed when the recognizer ends it (after the line-closing silence or at its length limit), at a sentence end or a comma cut while one sentence per line is on (RE8), or at Stop (SE3); the unit that is translated and saved | segment, utterance, result |
| picked text | Text the user picks for translation by a deliberate action each time, such as a hotkey on a selection; checked for private parts before it is sent (B1). A feature may name its own use of it, such as "lookup" | subtitle, final (it was never spoken) |
| piece | One line that one sentence per line (RE8) cuts from an engine line; each piece is a final | sub-line, sub-sentence, split line |
| engine line | The recognizer's own line, from one close to the next: after the line-closing silence, at its length limit, or at Stop; while it is open, its text is the open sentence | raw line, recognizer line |
| one sentence per line | The rule (RE8) and its switch that end a line at each sentence end and a long one at a comma; its step in the pipeline is "sentence lines" | sentence splitting, segmentation |
| session | The span from Start to Stop; saved files and their times belong to one session | recording (when a session is meant), run |
| echo guard | The rule that drops a microphone final repeating recent PC text (CA6) | echo cancellation, AEC -- the tool does not process the audio |
| silence watchdog | The capture rule that feeds silence when loopback packets stop (CA4) | heartbeat, keep-alive |
| line-closing silence | The silence after speech that ends the open sentence as a final, on either stream; its number is a Settings Contract row | trailing silence, endpoint silence, silence setting |
| engine interface | The one interface every recognition model sits behind (RE1) | ASR adapter, backend |
| real-time factor | Processing time divided by audio time; at most 0.5 per stream passes the speed bar | speed score, RTF (without the full term on first use) |
| mixed error rate | Character error rate on Chinese plus word error rate on English, over one test set | accuracy score, WER (when the mixed rate is meant) |
| PC test | The model-selection gate run on the target PC (RE4) | benchmark (unqualified), eval |
| Test my PC | The in-app feature that runs the PC test's measurement on a friend's hardware (RE6) | benchmark mode, self-test |
| reference text | The corrected text the PC test grades candidates against | transcript, transcript file, answer key |
| PC-test recordings | The user's own speech and PC audio recorded for the PC test, kept only as the test set | samples, test audio (unqualified), audio file |
| language pair | The two languages a final is translated between (default English and Chinese) | language setting, target language (unqualified) |
| direction rule | Chinese characters against English words decide a mixed final's source language (TR3) | language detection (unqualified) |
| translator | The component that turns a final into its translation line, and translates picked text | translation engine, MT |
| provider | A service that translates: Microsoft, Anthropic, OpenAI, xAI, DeepSeek, or a custom one | vendor, backend |
| connector | One of the two code paths to paid providers: Claude, or OpenAI-compatible (TR5) | adapter, plugin, driver |
| preset | A named provider default inside a connector: base URL plus model | profile, template |
| key | A provider's API key, stored in Windows Credential Manager | token, secret -- "token" means a design token or a unit of AI usage here |
| quota | A provider's usage limit, counted by the tool per month (TR7) | allowance, credits |
| "not translated" mark | The dim mark on a line whose translation failed after its retries (TR8) | error line, failed subtitle |
| transcript file | A saved session's text, as plain text or SRT (TF1-TF5) | log, caption file, subtitle file |
| cue | One numbered SRT entry: times, original line, translation line | subtitle block, entry (for SRT) |
| audio file | A saved session's audio, one mixed MP3 (AF1-AF5) | recording (when the MP3 is meant), PC-test recordings |
| save folder | The one folder that holds transcript and audio files (SF1-SF3) | output folder, transcript folder |
| theme | A named set of semantic token values for the subtitle window (DI2) | skin, style preset |
| Settings Contract | The confirmed table of per-user defaults (phase-1-discovery.md) | config file (that is where it is saved), preferences |

## Workflow terms

| Canonical term | Meaning | Do NOT use instead |
|---------------|---------|-------------------|
| entry file | `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` -- the file an agent reads at session start | root file, main file, config file |
| companion file | `.workflow-references/*.md` -- reference files loaded on demand | helper file, support file |
| milestone | One of the build stages M1-M6 in phase-2-execution.md, each ending at its gate | sprint, phase (phases are PHASE 1 and PHASE 2) |
| check ladder | The three rungs a check can stand on -- A-check, O-check, J-check -- and what each may claim | tier, level, test tier, severity |
| A-check | A script or tool reads the artifact and returns pass or fail; may claim PASS alone | automated test (unqualified), static check |
| O-check | Run the artifact, then assert a required literal appears in its output; may claim PASS only with the literal quoted | behavioral test, observation |
| J-check | Judgment against a rubric, no tool deciding it; never a bare PASS | review, manual test |
| check atom | One condition-action rule -- the unit a single check points at | unit, item, test case |
| red evidence | The recorded failing run of a check, produced before the rule or code it checks was written | failing test, red bar |
| sub-agent | A second agent loop launched with an empty window, a brief, and usually narrower tools; it returns a report | SubAgent, child agent, helper agent |
| brief | The written request to a sub-agent: goal, inputs (including decisions already made), what to return, done criteria, evidence to attach | task prompt, handoff note |
| temp clear pass | Deleting the temp files the current run created (temp location: `.tmp/`) -- before every commit and when the task finishes | cleanup (unqualified), purge, sweep |

## Visual terms

| Canonical term | Meaning | Do NOT use instead |
|---------------|---------|-------------------|
| design token | A design decision given a name and defined in one place | variable, constant (when the decision is meant) |
| semantic token | A token naming a role (`text_translation`, `state_recording`); the layer the composed layer consumes | alias token, theme variable |
| raw value | A literal typed into the composed layer instead of a token -- a hex color, a px length, a point size | hardcoded value, magic number -- when a raw value in the composed layer is meant |
| composed layer | The Qt stylesheets and the widget and paint code that render the windows | frontend, output, implementation |
| value set | The small enumerated set of legal values for one dimension, fixed before building | scale (except the H4 name "type scale"), palette (for non-color dimensions) |
| base color | One of the <=3 hues the app is built from; pure white and black are not base colors | primary color, theme color |
| ramp | The ordered lightness or transparency steps derived from one base color | gradient, shades, tints -- when the ramp is meant |
