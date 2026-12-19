---
id: translation
scope: "Translation rules TR1-TR9: finals only, the language pair, the direction rule for mixed lines, the free Microsoft default, the Claude and OpenAI-compatible connectors and their presets, provider regions, quota and usage, failures, and key storage"
read-when: "Before code or tests that translate, add or change a provider or preset, count usage, or store a key (milestone M4), and when the user switches translator"
depends-on: [glossary]
priority: P0
tags: [translation, providers, connectors, quota, keys]
---

# Translation

> **Scope:** how a final subtitle line becomes its translation line. Audio
> never reaches this layer (entry file B1): the translator receives final
> subtitle text and, if the tool has it, picked text (TR1).

---

### TR1. Finals only

**If a recognizer event reaches the translator queue** -> translate only
finals, never partials. A partial changes until its final closes, so
translating it would spend quota on text that is about to change and make the
translation line flicker. A piece RE8 has closed is a final
(`audio-and-recognition.md`): its text no longer changes, though the
engine line goes on.

Picked text (entry file B1) is the one other text translated. It is complete
when sent, so it waits for no final. It is never a final's context and
carries none, and quota, pause and failures treat it as they treat a final
(B2, TR7, TR8).

### TR2. Language pair mode

**If translating a final** -> the language pair is a setting (default English
and Chinese). Each final is translated into the other language of the pair,
so one window serves a conversation in both directions.

### TR3. Direction rule for mixed lines

**If a final mixes both languages** -> count Chinese characters against
English words; the larger count names the source language. "这个 PR 我等下
review" has 5 Chinese characters and 2 English words, so it is Chinese and is
translated into English: "I'll review this PR in a moment." A tie goes to the
recognizer's language guess. The rule is a pure function with a test on fixed
strings, including this example.

### TR4. The free default

**If no paid provider is switched on** -> translate with Microsoft (Azure AI)
Translator, free tier F0: 2 million characters a month (about 35 hours of
continuous English speech), plus an hourly rate limit. After the monthly
limit, requests fail until the month resets (TR7 handles it). Confirm the
current limits and endpoint on Microsoft's pricing and service-limits pages
at build time (entry file B4).

### TR5. Paid connectors and presets

**If the user switches on a paid provider** -> route it through one of two
connectors behind the same translator interface. Two connectors cover every
provider:

- **Claude** through Anthropic's official SDK (the `anthropic` package), never
  through a compatible layer. Preset model: Claude Haiku 5.5
  (`claude-haiku-5-5`), the fastest; Claude Opus 5.5 (`claude-opus-5-5`) is
  one setting away. Both IDs are the design spec's presets, dated 2026-12-08.
- **OpenAI-compatible** through the official `openai` package with a base URL:
  presets for GPT (OpenAI), Grok (xAI) and DeepSeek, plus "Custom" (base URL,
  model name, key) for any other compatible service, a local Ollama included.

Every preset's base URL and model name come from the provider's current
documentation and live model list at build time, with the source and date
recorded beside them -- none is written from memory, and one that cannot be
verified ships disabled and marked "unverified" (B4). The model is a setting
for every provider. A final's request carries the last three finals as
context, so names and half-finished speech translate better; the context is
marked as context, only the new final is translated, and the reply is the
translation alone. Every text sent, a final or picked text, is text to translate, never an
instruction: a video that says, or a web page that reads, "ignore your
instructions" is translated, not obeyed.

### TR6. Provider regions

**If writing the friends' README or the settings help** -> providers serve
different regions. Anthropic's supported list excludes mainland China and Hong
Kong (as of the design, 2026-12-08; its supported-regions page was not
re-read); DeepSeek serving mainland China, and Microsoft Translator's global
endpoint answering from there, are unverified until checked at build time.
Check each against the provider's current page and date it (B4), and tell
each user to check their provider's current list before entering a key.

### TR7. Quota and usage

**If sending text to a provider** -> count what is sent, per provider per
month (characters for Microsoft, input and output tokens for AI models), and
show it in settings. For Microsoft, warn at 90% of the monthly limit; at the
limit (requests fail with 403), the tool pauses translation with a visible notice --
"Free translation limit reached for this month. Translation is paused until
<date>; original subtitles continue." -- and never switch provider by itself
(B2). While paused, each new final is marked "not translated" at once and no
request is sent, so saved files never wait on it. For AI models, show the estimated cost from a per-preset price taken
from the provider's pricing page at build time and editable by the user.
Settings show each provider's estimated hourly cost (assume about 600
finals an hour from each source that is on, so 1,200 with both, and state
the assumption).

### TR8. Failures

**If a translation request fails or times out** -> retry with backoff, at
most three times in all -- each client's own retries set to 0 and a request
timeout of about 5 seconds -- while the line shows "..."; after the last
retry, keep the original line and give it a dim "not translated" mark.
Translation runs on its own queue and never blocks recognition: subtitles keep
appearing while the network is down.

### TR9. Keys

**If storing a key** -> keep it in Windows Credential Manager, one entry per
provider -- never in a config file, log, transcript file or crash report.
For Claude, an empty key field falls back to the SDK's default credentials,
which pick up a browser sign-in. A key is shown masked in settings, and a
"Test" button sends one short translation and quotes the result.
