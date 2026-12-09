# Test fixtures

## `zh_en_librivox.wav`

The test WAV the app decodes in the clean-sandbox test (`packaging-and-release.md`
PK5) and in `--decode-wav` checks: 12.15 s, 16 kHz, mono, 16-bit PCM,
388,846 bytes, SHA-256
`b01fd60a60f9093eaa2c6bd68503fb6dcf3a8a1199ae06366964ac7ac4e74127`.

It joins two public-domain LibriVox recordings, with 0.5 s of silence between
them. Both are marked **Public Domain Mark 1.0** on archive.org (checked
2026-12-09), so the file may be copied and redistributed. They are volunteer
recordings published for anyone to use, not anyone's private voice.

| Part | Source recording (archive.org item, file) | Cut | Passage |
|---|---|---|---|
| Chinese | `call_to_arms_jl_librivox`, `calltoarms_01_lu_64kb.mp3` (SHA-1 `2bc1230d2445be11fe0b83e9261e50abf7f89562`): Lu Xun, 呐喊 (Call to Arms), 自序, read by Jing Li | 24.80-30.05 s | The opening sentence of 自序, up to 后来大半忘却了 |
| English | `gettysburgaddress_150anniv_1311_librivox`, `gettysburgaddress_lincoln_amb_64kb.mp3` (SHA-1 `681f4ac6a5b32e3ec4f0761426ed63e3abc2e7be`): Abraham Lincoln, The Gettysburg Address, read by AMB | 8.45-14.85 s | "Four score and seven years ago" to "a new nation" |

The cuts sit inside pauses found from the audio's loudness. The source SHA-1
values match the checksums archive.org publishes.

Rebuild it from the two MP3s with ffmpeg:

```sh
ffmpeg -i calltoarms_01_lu_64kb.mp3 -i gettysburgaddress_lincoln_amb_64kb.mp3 -filter_complex \
"[0:a]atrim=24.8:30.05,asetpts=PTS-STARTPTS,aresample=16000,aformat=sample_fmts=s16:channel_layouts=mono[zh];aevalsrc=0:c=mono:s=16000:d=0.5,aformat=sample_fmts=s16[gap];[1:a]atrim=8.45:14.85,asetpts=PTS-STARTPTS,aresample=16000,aformat=sample_fmts=s16:channel_layouts=mono[en];[zh][gap][en]concat=n=3:v=0:a=1[out]" \
-map "[out]" -map_metadata -1 -fflags +bitexact -flags:a +bitexact -c:a pcm_s16le zh_en_librivox.wav
```

**Decoded by X-ASR-zh-en (480 ms) on 2026-12-09:**
我在年轻时候也曾经做过许多梦， 后来大半忘却了。 Four score and seven years ago, our fathers brought forth upon this continent a new nation

That line records what the model heard; it is not reference text. A verified
reference text, with its source, is added at milestone M2, when fixed clips
are scored for error rate.

`*.wav` is gitignored so private recordings never enter the repository; this
file was added on purpose with `git add -f`.
