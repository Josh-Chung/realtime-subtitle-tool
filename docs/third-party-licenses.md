# Third-party licenses

Every library, model, test set and tool this project uses, with its license,
recorded **before** it is added (entry file B5). Nothing here forbids
redistribution, and no AGPL code is used. This file feeds the third-party
notices shipped with each release (`packaging-and-release.md` PK4); the M6
gate checks those notices against the lock file and the model manifest.

Licenses were read on 2026-12-09 from each package's PyPI page for the exact
version (`https://pypi.org/pypi/<name>/<version>/json`) unless a row names
another source. The lock files (`requirements.txt`, `requirements-dev.txt`)
pin the exact versions; when a version changes, re-check its row.

## Shipped with the app (`requirements.txt`)

| Package | Version | License | Notes |
|---|---|---|---|
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | |
| PyAudioWPatch | 0.2.12.9 | Apache-2.0 | WASAPI capture, loopback included. PortAudio is compiled into its `_portaudiowpatch.cp312-win_amd64.pyd` (see the next table) |
| sherpa-onnx | 2.0.4 | Apache-2.0 | Recognition |
| sherpa-onnx-core | 2.0.4 | Apache-2.0 | Native core of sherpa-onnx |

## Shipped components that are not pip packages

| Component | Version | License | Source |
|---|---|---|---|
| Python | 3.12.10 | PSF-2.0 | winget package `Python.Python.3.12`, publisher Python Software Foundation; https://docs.python.org/3/license.html |
| PyInstaller bootloader | 6.22.3 | GPL-2.0-or-later with an exception that allows any license for the programs it builds | PyPI |
| PortAudio | v19, commit `8b6d16f` (inside PyAudioWPatch 0.2.12.9) | MIT-style PortAudio license (Copyright (c) 1999-2006 Ross Bencina and Phil Burk) | https://raw.githubusercontent.com/PortAudio/portaudio/master/LICENSE.txt; the commit is named in PyAudioWPatch's README. Built without ASIO |

## Checked now, added at a later milestone

| Package | Version checked | License | Milestone | Notes |
|---|---|---|---|---|
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) | M5 | Essentials only (Qt Core, GUI, Widgets). PySide6-Addons, -WebEngine and -Pdf are left out: Qt states some add-on modules are GPL-only, which would force GPL on the app (https://www.qt.io/licensing/open-source-lgpl-obligations). LGPL duties: ship the license text, offer the source, keep the libraries as replaceable files (PK4) |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) | M5 | Required by PySide6-Essentials |
| keyring | 25.7.0 | MIT | M4 | Windows Credential Manager (TR9) |
| anthropic | 2.18.0 | Apache-2.0 | M4 | Claude connector (TR5) |
| openai | 3.66.0 | Apache-2.0 | M4 | OpenAI-compatible connector (TR5) |
| httpx | 0.29.0 | BSD-3-Clause | M4 | HTTP client for Microsoft Translator |
| MP3 encoder | -- | to be chosen | M5 | Chosen under PK4: a license that allows bundling, as a separate DLL if LGPL |

Their own dependencies are recorded here when they enter a lock file.

## Development only, never shipped (`requirements-dev.txt`)

| Package | Version | License |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pyinstaller | 6.22.3 | GPL-2.0-or-later with the bootloader exception (see above) |
| pyinstaller-hooks-contrib | 2026.11 | Apache-2.0 and GPL-2.0 (PyPI classifiers); which parts end up in the build is checked at M6 |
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
| Inno Setup | -- | recorded at M6, before installing | |
| ffmpeg | 8.0.1 (gyan.dev full build) | GPL-3.0-or-later (read from `ffmpeg -L`; built with `--enable-gpl --enable-version3`) | Used once to cut and join the public-domain test WAV; its output is not covered by its license, and ffmpeg is never shipped |

## Models and test sets

Models are downloaded to the user's models folder and never bundled (RE5);
each file's pin is in `src/realtime_subtitles/recognition/models.toml`. The
PC-test shortlist and test set are added at M2.

| Item | License | Source | Use |
|---|---|---|---|
| X-ASR-zh-en, streaming, 480 ms chunks | Apache-2.0 (model card and `config.json`, read 2026-12-09) | https://huggingface.co/GilgameshWind/X-ASR-zh-en, revision `689ff18c584d29910da37b6fe904db0c1489c9d1` | Default recognition model; downloaded, not shipped |
| LibriVox: Lu Xun, 呐喊 (Call to Arms), 自序, read by Jing Li | Public Domain Mark 1.0 (archive.org metadata, read 2026-12-09) | archive.org item `call_to_arms_jl_librivox` | 5.25 s inside the shipped test WAV (`tests/fixtures/README.md`) |
| LibriVox: Abraham Lincoln, The Gettysburg Address, read by AMB | Public Domain Mark 1.0 (archive.org metadata, read 2026-12-09) | archive.org item `gettysburgaddress_150anniv_1311_librivox` | 6.4 s inside the shipped test WAV |
