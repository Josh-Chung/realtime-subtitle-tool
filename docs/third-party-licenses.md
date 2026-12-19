# Third-party licenses

Every library, model, test set and tool this project uses, with its license,
recorded **before** it is added (entry file B5). Nothing here forbids
redistribution, and no AGPL code is used. This file feeds the third-party
notices shipped with each release (`packaging-and-release.md` PK4):
`packaging/notices.py` builds `THIRD-PARTY-NOTICES.txt` from this file's
tables, the license files inside the installed packages, Qt's own
attribution files and the license texts pinned in `packaging/licenses.toml`,
and the build stops while any locked package, component or model lacks an
entry or a text (tested in `tests/packaging/test_notices.py`). Dated research
notes in brackets stay here and are left out of the notices.

Licenses were read on 2026-12-09 from each package's PyPI page for the exact
version (`https://pypi.org/pypi/<name>/<version>/json`) unless a row names
another source. The lock files (`requirements.txt`, `requirements-dev.txt`)
pin the exact versions; when a version changes, re-check its row.

## Shipped with the app (`requirements.txt`)

| Package | Version | License | Notes |
|---|---|---|---|
| annotated-types | 0.8.0 | MIT (PyPI, read 2026-12-10) | Needed by pydantic |
| anthropic | 2.19.0 | Apache-2.0 (PyPI, read 2026-12-10) | Claude connector (TR5), Anthropic's official SDK |
| anyio | 4.16.0 | MIT (PyPI, read 2026-12-10) | Needed by httpx2, anthropic and openai |
| comtypes | 1.5.0 | MIT (PyPI, read 2026-12-10) | Windows Core Audio, read-only: device-change detection (CA5) and the M3 devices-untouched check. Pure Python, no dependencies. The interface definitions are the project's own, taken from the Windows SDK headers (`audio/core_audio.py`) |
| docstring-parser | 0.18.0 | MIT (PyPI, read 2026-12-10) | Needed by anthropic |
| h11 | 0.16.0 | MIT (PyPI, read 2026-12-10) | Needed by httpcore2 |
| httpcore2 | 2.18.1 | BSD-3-Clause (PyPI, read 2026-12-10) | Needed by httpx2 |
| httpx2 | 2.18.1 | BSD-3-Clause (PyPI, read 2026-12-10) | HTTP client for Microsoft Translator; the one anthropic and openai already use (the planned `httpx` 0.29.0 is not used) |
| idna | 3.21 | BSD-3-Clause (PyPI, read 2026-12-10) | Needed by httpx2 |
| jaraco.classes | 3.4.0 | MIT (PyPI classifier, read 2026-12-10) | Needed by keyring |
| jaraco.context | 6.1.2 | MIT (PyPI, read 2026-12-10) | Needed by keyring |
| jaraco.functools | 4.6.0 | MIT (PyPI, read 2026-12-10) | Needed by keyring |
| jiter | 0.19.0 | MIT (PyPI, read 2026-12-10) | Needed by anthropic and openai |
| keyring | 25.7.0 | MIT (PyPI, read 2026-12-10) | Windows Credential Manager, one entry per provider's key (TR9) |
| more-itertools | 11.2.1 | MIT (PyPI, read 2026-12-10) | Needed by the jaraco packages |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | |
| openai | 3.66.0 | Apache-2.0 (PyPI, read 2026-12-10) | OpenAI-compatible connector (TR5), OpenAI's official SDK |
| opentelemetry-api | 1.46.1 | Apache-2.0 (PyPI, read 2026-12-10) | Needed by anthropic: the tracing interface only, which does nothing without the separate OpenTelemetry SDK; that SDK is not installed, so nothing is traced or sent (B1) |
| PyAudioWPatch | 0.2.12.9 | Apache-2.0 | WASAPI capture, loopback included. PortAudio is compiled into its `_portaudiowpatch.cp312-win_amd64.pyd` (see the next table) |
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) (PyPI, re-read 2026-12-10) | Essentials only (Qt Core, GUI, Widgets). PySide6-Addons, -WebEngine and -Pdf are left out: Qt states some add-on modules are GPL-only, which would force GPL on the app (https://www.qt.io/licensing/open-source-lgpl-obligations). LGPL duties: ship the license text, offer the source, keep the libraries as replaceable files (PK4) |
| pydantic | 2.14.4 | MIT (PyPI, read 2026-12-10) | Needed by anthropic and openai |
| pydantic-core | 2.50.5 | MIT (PyPI, read 2026-12-10) | Needed by pydantic |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause (PyPI, read 2026-12-10) | Needed by keyring on Windows (also a development tool's dependency, below) |
| sherpa-onnx | 2.0.4 | Apache-2.0 | Recognition |
| sherpa-onnx-core | 2.0.4 | Apache-2.0 | Native core of sherpa-onnx |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) (PyPI, re-read 2026-12-10) | Required by PySide6-Essentials |
| sniffio | 1.3.1 | MIT OR Apache-2.0 (PyPI, read 2026-12-10) | Needed by anthropic and openai |
| truststore | 0.10.5 | MIT (PyPI, read 2026-12-10) | Needed by httpx2, and used by the model download (`infra/pinned.py`): TLS checks go through Windows' own verifier, which fetches a missing root certificate on a fresh PC |
| typing-extensions | 4.16.0 | PSF-2.0 (PyPI, read 2026-12-10) | Needed by pydantic, anthropic and openai |
| typing-inspection | 0.4.5 | MIT (PyPI, read 2026-12-10) | Needed by pydantic |
| winrt-runtime | 4.2.1 | MIT (PyPI license expression, read 2026-12-19) | Python's WinRT bindings (pywinrt), for reading by copying (#7 F1): the tool deletes its own copy from Windows' clipboard history (`Clipboard.GetHistoryItemsAsync`, `DeleteItemFromHistory`); the runtime the namespace packages below build on |
| winrt-Windows.ApplicationModel.DataTransfer | 4!10.0.28000.3231 | MIT (PyPI license expression, read 2026-12-19) | Python's WinRT bindings (pywinrt), for reading by copying (#7 F1): the tool deletes its own copy from Windows' clipboard history (`Clipboard.GetHistoryItemsAsync`, `DeleteItemFromHistory`); the clipboard and its history |
| winrt-Windows.Foundation | 4!10.0.28000.3231 | MIT (PyPI license expression, read 2026-12-19) | Needed by winrt-Windows.ApplicationModel.DataTransfer |
| winrt-Windows.Foundation.Collections | 4!10.0.28000.3231 | MIT (PyPI license expression, read 2026-12-19) | Needed by winrt-Windows.ApplicationModel.DataTransfer |
| winrt-Windows.Storage.Streams | 4!10.0.28000.3231 | MIT (PyPI license expression, read 2026-12-19) | Needed by winrt-Windows.ApplicationModel.DataTransfer |
| lameenc | 1.9.0 | LGPL-3.0-or-later (PyPI and the repository's LICENSE, read 2026-12-10) | The MP3 encoder (AF2, PK4), Josh's choice on 2026-12-10. It builds LAME into its one `.pyd` module, which stays a separate, replaceable file in the one-folder build. LAME is "licensed under the LGPL" (https://lame.sourceforge.io/, no version number given; read 2026-12-10); lameenc's `CMakeLists.txt` on main fetches LAME 4.0 (SHA-256 pinned there). LAME's own decoder, mpglib, is GPL (https://lame.sourceforge.io/license.txt): lameenc builds without it (`--disable-decoder`; on Windows `patch-lame.cmake` removes the mpglib sources and `HAVE_MPGLIB`, and LAME 4.0 no longer ships them), read 2026-12-10; the M6 notices check confirms it in the shipped module |

## Shipped components that are not pip packages

| Component | Version | License | Source |
|---|---|---|---|
| Python | 3.12.10 | PSF-2.0 | winget package `Python.Python.3.12`, publisher Python Software Foundation; https://docs.python.org/3/license.html |
| Inno Setup's setup and uninstall programs, inside every installer built with it | 7.1.1 | Inno Setup License (see Tools, below); unmodified, so its About box keeps the copyright notices and web site address the license asks for. Its English, Simplified Chinese and Traditional Chinese message files (`Default.isl`, `Languages\ChineseSimplified.isl`, `Languages\ChineseTraditional.isl`) come from Inno Setup's own install, under the same license: it covers "all of the documentation and software included in the Inno Setup package" (the installed `license.txt`, read 2026-12-18; the Chinese files credit their translators and name no other license). Setup shows the one that matches Windows' UI language (issue #5) | Inno Setup 7.1.1 |
| PyInstaller bootloader and run-time hooks | 6.22.3 | Bootloader: GPL-2.0-or-later with an exception that allows any license for the programs it builds; run-time hooks: Apache-2.0 (PyInstaller's `COPYING.txt`, read 2026-12-12) | PyPI. The build's run-time hooks (`pyi_rth_inspect`, `pkgutil`, `multiprocessing`, `pyside6`, `setuptools`) all come from PyInstaller itself |
| Qt | 6.12.1 (inside PySide6-Essentials) | LGPL-3.0-only (see PySide6-Essentials) | https://download.qt.io/official_releases/qt/6.12/6.12.1/. The build carries Qt Core, GUI, Widgets, Network and Svg, with the plugins PyInstaller collects for them (platforms, styles, image formats, icon engines, TLS, network information), unmodified. The third-party code inside those parts (47 entries) comes from Qt's own `qt_attribution.json` files in `qtbase` and `qtimageformats` at tag `v6.12.1`, with the license files they name, all pinned in `packaging/licenses.toml` (read 2026-12-12; cross-checked against https://doc.qt.io/qt-6/licenses-used-in-qt.html, "Qt 6.12"). Qt's software OpenGL renderer, `opengl32sw.dll` (Mesa llvmpipe, 20 MB), is left out of the build: the app draws with Qt's painter only and never loads it (Josh, 2026-12-12). Qt's translation catalogs (the 33 `qtbase_*.qm` files PySide6's hook bundles; a Chinese interface loads `qtbase_zh_CN` and `qtbase_zh_TW`, issue #5) come from Qt's `qttranslations` module, whose `licenseRule.json` at tag `v6.12.1` gives every file `LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` (https://code.qt.io/cgit/qt/qttranslations.git/plain/licenseRule.json?h=v6.12.1, read 2026-12-18): the same choice as Qt, used under the LGPL-3.0 |
| ONNX Runtime | 1.28.2 (inside sherpa-onnx-core, `onnxruntime.dll`) | MIT | https://github.com/microsoft/onnxruntime at tag `v1.28.2`: its `LICENSE` and `ThirdPartyNotices.txt`, pinned in `packaging/licenses.toml` (read 2026-12-12); the version is read from the DLL |
| Microsoft Visual C++ runtime (`MSVCP140*.dll`, `VCRUNTIME140*.dll`) | as shipped with Python 3.12.10 and PySide6 6.12.1 | Microsoft's redistribution terms: the files in Visual Studio's `VC\redist` folder may be copied and distributed with a program, unmodified (https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution, read 2026-12-12; the page does not name the DLLs one by one) | Copied by the build from Python and PySide6, unmodified |
| PortAudio | v19, commit `8b6d16f` (inside PyAudioWPatch 0.2.12.9) | MIT-style PortAudio license (Copyright (c) 1999-2006 Ross Bencina and Phil Burk) | https://raw.githubusercontent.com/PortAudio/portaudio/master/LICENSE.txt; the commit is named in PyAudioWPatch's README, and the notices quote `LICENSE.txt` at that commit (pinned 2026-12-12). Built without ASIO |
| Noto Sans SC: `NotoSansSC-Regular.otf`, `NotoSansSC-Bold.otf`, unmodified | Noto Sans CJK subset OTF at commit `f8d1575` (2024-09-19); the files last changed on 2021-04-30 | SIL Open Font License 1.1 (`Sans/LICENSE` at that commit, shipped beside the fonts) | https://github.com/notofonts/noto-cjk, folder `Sans/SubsetOTF/SC`; sizes and git blob ids read from the GitHub API on 2026-12-10 and matched by the download; pins in `src/realtime_subtitles/ui/fonts.toml`. Fetched by a build step and shipped inside the app, never committed (Josh, 2026-12-10). The OFL allows bundling with any software; the fonts may not be sold on their own |

## Checked now, added at a later milestone

None at the moment.

Their own dependencies are recorded here when they enter a lock file.

## Development only, never shipped (`requirements-dev.txt`)

| Package | Version | License |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pyarrow | 26.0.1 | Apache-2.0 (PyPI, read 2026-12-09); reads the ASCEND test file to cut the public test slice |
| srt | 3.5.3 | MIT (PyPI, read 2026-12-10); parses the SRT transcript file in the M5 gate tests (TF4) |
| pyinstaller | 6.22.3 | GPL-2.0-or-later with the bootloader exception (see above) |
| pyinstaller-hooks-contrib | 2026.11 | Apache-2.0 and GPL-2.0 (PyPI classifiers); none of its files end up in the build: checked at M6 (2026-12-12), its folders appear only as hook search paths, never in the bundled modules or files |
| altgraph | 0.17.5 | MIT |
| colorama | 0.4.6 | BSD (PyPI classifier) |
| iniconfig | 2.3.1 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pefile | 2024.8.26 | MIT |
| pluggy | 1.7.0 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| setuptools | 84.2.1 | MIT |

## Tools, not shipped

| Tool | Version | License | Source |
|---|---|---|---|
| uv | 0.13.13 | Apache-2.0 OR MIT | winget package `astral-sh.uv`, publisher Astral Software Inc. |
| Inno Setup (the compiler, `ISCC.exe`) | 7.1.1 | Inno Setup License: use for any purpose, commercial included, and redistribution are allowed; binary copies keep the copyright notices and web site addresses; the origin is not misrepresented (https://jrsoftware.org/files/is/license.txt, read 2026-12-12) | https://jrsoftware.org/isdl.php, "Recommended" (read 2026-12-12); also winget package `JRSoftware.InnoSetup.7`; installed per-user. Builds the installer (PK2) |
| ffmpeg | 8.0.1 (gyan.dev full build) | GPL-3.0-or-later (read from `ffmpeg -L`; built with `--enable-gpl --enable-version3`) | Used once to cut and join the public-domain test WAV; its output is not covered by its license, and ffmpeg is never shipped |

## Ideas only, no code used

| Project | License | Source | What was taken |
|---|---|---|---|
| Pot (pot-desktop) and its selection library | GPL-3.0 (GitHub's license detection of each repository's `LICENSE`, read 2026-12-19) | https://github.com/pot-app/pot-desktop and https://github.com/pot-app/Selection | Selection translation's order (#7): read the selection through UI Automation first, and copy only where that fails. The idea only: no code, text or asset was copied (B5); `lookup/selection.py` and `lookup/copying.py` are written from Microsoft's documentation and the Windows SDK headers |

## Models and test sets

Models are downloaded to the user's models folder and never bundled (RE5);
each file's pin is in `src/realtime_subtitles/recognition/models.toml`. The
PC-test shortlist (RE3) and its public test slice were approved by Josh on
2026-12-09; SenseVoice-Small is tested, and shipped only if it wins the PC
test and Josh then accepts its license.

| Item | License | Source | Use |
|---|---|---|---|
| X-ASR-zh-en, streaming, 480 ms chunks | Apache-2.0 (model card and `config.json`, read 2026-12-09) | https://huggingface.co/GilgameshWind/X-ASR-zh-en, revision `689ff18c584d29910da37b6fe904db0c1489c9d1` | Default recognition model; downloaded, not shipped |
| sherpa-onnx streaming Zipformer, bilingual zh-en, 2023-02-20 (int8 encoder and joiner) | Apache-2.0 (Hugging Face model card, read 2026-12-09) | https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20, revision `98590b7ed6443e77b714204da2757d75e1a642f4` | PC-test candidate 2 (RE3); downloaded, not shipped |
| CT-Transformer punctuation, zh-en, vocab 272727 (int8 conversion by sherpa-onnx) | Apache-2.0 (the original's ModelScope page, `iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch`, read 2026-12-09; the conversion states no license of its own) | sherpa-onnx GitHub release `punctuation-models`, `sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12-int8.tar.bz2`, SHA-256 `c0d5aa5f8eeb686032345e180bedf39319dc2e0556781c6264bcadba8328a6e1` | Punctuation for candidate 2, which has none of its own (RE3); downloaded, not shipped |
| SenseVoice-Small (int8 conversion by sherpa-onnx) | FunASR Model Open Source License Agreement 1.1 (the conversion's `LICENSE` points to it; so does the original `FunAudioLLM/SenseVoiceSmall` card; text read 2026-12-09 from https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE at commit `a88f2d15366327d88924db50326fba7f29e9881a`). Allows use, copying, changing and sharing with credit and the model's name kept; also says "for reference and learning purposes only", ends the license for "unjustified denigration", and may be revised at any time | https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17, revision `2365baeacb507f821a0c8120fcee3d484dba7a07` | PC-test candidate 3 (RE3); tested only. Shipped only if it wins and Josh accepts this license then |
| Silero VAD (sherpa-onnx copy) | MIT (`snakers4/silero-vad` repository license, read 2026-12-09) | sherpa-onnx GitHub release `asr-models`, `silero_vad.onnx`, 643,854 bytes, SHA-256 `9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6` | Splits speech into phrases for candidate 3; downloaded, not shipped |
| ASCEND: A Spontaneous Chinese-English Dataset for Code-switching in Multi-turn Conversation (HKUST CAiRE), test split | CC BY-SA 4.0 (Hugging Face dataset card, read 2026-12-09) | https://huggingface.co/datasets/CAiRE/ASCEND, revision `737e9800ae31be9932ba8464c80366559bd28424`, `main/test-00000-of-00001.parquet` | About 5 minutes of mixed-language clips with their own transcripts: the public test slice (RE4). Test my PC (RE6) downloads it from the project's own GitHub release `test-slice-1`, pinned in `src/realtime_subtitles/pctest/test_slice.toml`, with a `CREDIT.md` giving this credit and license; the slice is shared under the same license (CC BY-SA 4.0), and the notices list it (Josh, 2026-12-12) |
| LibriVox: Lu Xun, 呐喊 (Call to Arms), 自序, read by Jing Li | Public Domain Mark 1.0 (archive.org metadata, read 2026-12-09) | archive.org item `call_to_arms_jl_librivox` | 5.25 s inside the shipped test WAV (`tests/fixtures/README.md`) |
| LibriVox: Abraham Lincoln, The Gettysburg Address, read by AMB | Public Domain Mark 1.0 (archive.org metadata, read 2026-12-09) | archive.org item `gettysburgaddress_150anniv_1311_librivox` | 6.4 s inside the shipped test WAV |
