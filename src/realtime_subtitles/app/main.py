"""Command line entry point.

--decode-wav decodes a WAV file; the clean-sandbox test runs it on the test
WAV (packaging-and-release.md PK5). --capture-test captures both sources for
a few seconds and counts their frames (the milestone M1 gate on the PC).
--record saves both sources as WAV files for the PC test (RE4).
--download-model downloads the speech model, checking every file (PK3).
--test-my-pc runs Test my PC (RE6): how well this PC keeps up, and what to
change; its window runs the same command, hidden.
With no command, the desktop app opens (app/gui.py). In the build,
RealtimeSubtitles.exe opens the app with no console window, and
RealtimeSubtitles-cli.exe runs the commands in a console.
"""

import argparse
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

from realtime_subtitles.app import model_download, read_selection, test_my_pc_command
from realtime_subtitles.app.capture_test import capture_command
from realtime_subtitles.app.live import live_command
from realtime_subtitles.app.record import default_folder, record_command
from realtime_subtitles.app.selfcheck import write_report
from realtime_subtitles.app.translate import translate_test_command
from realtime_subtitles.audio.convert import ALL_CHANNELS, Resampler, to_mono
from realtime_subtitles.infra import wording
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, FINAL, PC_AUDIO, Engine, RecognitionEvent
from realtime_subtitles.recognition.sherpa_engine import SherpaTransducerEngine
from realtime_subtitles.translation.keys import PROVIDERS, set_key_command


def decode_wav(path: Path, engine: Engine) -> list[RecognitionEvent]:
    """Feed a 16-bit PCM WAV through the same conversion as live audio."""
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError(f"{8 * wav.getsampwidth()}-bit audio; only 16-bit PCM WAV is supported")
        channels = wav.getnchannels()
        resampler = Resampler(wav.getframerate())
        frames_per_chunk = int(wav.getframerate() * CHUNK_SECONDS)
        events = []
        while raw := wav.readframes(frames_per_chunk):
            samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            events += engine.accept(resampler.process(to_mono(samples, channels, ALL_CHANNELS)))
        events += engine.accept(resampler.flush())
    return events + engine.finish()


def _fail(message: str) -> int:
    write_report(message, sys.stderr)
    return 1


def _decode_command(wav_path: Path, model_folder: Path | None, out: Path | None) -> int:
    spec = models.load_model_spec()
    folder = model_folder or models.model_dir(spec)
    if not wav_path.is_file():
        return _fail(f"WAV file not found: {wav_path}")
    problems = models.check_files(spec, folder)
    if problems:
        return _fail(f"Model files in {folder} are not usable: {'; '.join(problems)}")
    engine = SherpaTransducerEngine(spec, folder, PC_AUDIO)
    try:
        events = decode_wav(wav_path, engine)
    except (wave.Error, ValueError, EOFError) as error:
        return _fail(f"Cannot read {wav_path.name}: {error}")
    finals = [event for event in events if event.kind == FINAL]
    write_report("\n".join(f"[{e.start:6.2f} - {e.end:6.2f}] {e.text}" for e in finals), sys.stdout)
    if out:
        out.write_text("".join(f"{event.text}\n" for event in finals), encoding="utf-8")
    return 0


def give_output_a_place() -> None:
    """In the windowed app there is no console, and Python sets sys.stdout and
    sys.stderr to None: a write would fail. They then write to nothing."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    give_output_a_place()
    parser = argparse.ArgumentParser(prog="realtime-subtitles", description="Live bilingual subtitles.")
    mode = parser.add_mutually_exclusive_group()  # no command: the desktop app
    mode.add_argument("--decode-wav", type=Path, metavar="WAV", help="decode a 16-bit PCM WAV file")
    mode.add_argument("--capture-test", type=float, metavar="SECONDS", help="capture PC audio and the microphone")
    mode.add_argument("--record", type=float, metavar="SECONDS", help="record both sources to WAV files for the PC test")
    mode.add_argument("--session", type=float, metavar="SECONDS", help="run a live session: both sources, subtitles printed")
    mode.add_argument("--download-model", action="store_true",
                      help="download the speech model into your models folder (or --model-dir), checking every file")
    mode.add_argument("--test-my-pc", action="store_true",
                      help="measure how well this PC keeps up, and get settings advice (10 minutes, up to 30)")
    mode.add_argument("--set-key", choices=sorted(PROVIDERS), metavar="PROVIDER",
                      help=f"keep a translation key in Windows Credential Manager ({', '.join(sorted(PROVIDERS))})")
    mode.add_argument("--translate-test", choices=sorted(PROVIDERS), metavar="PROVIDER",
                      help="translate two fixed test lines with this provider, and check the replies")
    mode.add_argument("--read-selection", type=float, metavar="SECONDS",
                      help="wait, then read the text selected in another program (nothing is copied)")
    mode.add_argument("--check-clipboard-history", action="store_true",
                      help="copy a marker text, delete it from clipboard history and put your clipboard back "
                           "(changes the clipboard for a moment)")
    parser.add_argument("--model-dir", type=Path, help="folder with the model files (default: your models folder)")
    parser.add_argument("--out", type=Path, help="also write the decoded finals to this file, as UTF-8")
    parser.add_argument("--record-dir", type=Path, help="folder for --record (default: pc-test in the data folder)")
    parser.add_argument("--no-text", action="store_true", help="with --session: print notices and counts, not the lines")
    parser.add_argument("--translator", choices=sorted(PROVIDERS), metavar="PROVIDER",
                        help="with --session: translate with this provider (default: Microsoft Translator)")
    parser.add_argument("--translation-model", default="", metavar="MODEL", help="the translation model, if not the preset's")
    parser.add_argument("--region", default="", help="a regional Microsoft Translator resource's region")
    parser.add_argument("--base-url", default="", help="the Custom provider's base URL")
    parser.add_argument("--minutes", type=float, default=10, help=argparse.SUPPRESS)  # Test my PC's run length, for checks
    parser.add_argument("--report", type=Path, help=argparse.SUPPRESS)  # the file Test my PC's window reads
    parser.add_argument("--language", choices=wording.LANGUAGES, help=argparse.SUPPRESS)  # the window's, for its words
    args = parser.parse_args(argv)
    if args.language:
        wording.use(args.language)
    if args.set_key is not None:
        write_report(set_key_command(args.set_key), sys.stdout)
        return 0
    choice = {"model": args.translation_model, "region": args.region, "base_url": args.base_url}
    if args.translate_test is not None:
        report, code = translate_test_command(args.translate_test, **choice)
        write_report(report, sys.stdout)
        return code
    if args.session is not None:
        def show(text: str) -> None:
            write_report(text, sys.stdout)
            sys.stdout.flush()

        report, code = live_command(args.session, not args.no_text, show, translator=args.translator, **choice)
        write_report(report, sys.stdout)
        return code
    if args.capture_test is not None:
        report, code = capture_command(args.capture_test)
        write_report(report, sys.stdout)
        return code
    if args.record is not None:
        folder = args.record_dir or default_folder()
        write_report(f"Getting ready to record {args.record:g} s into {folder.resolve()} ...", sys.stdout)

        def announce():
            write_report("Recording now: speak or play audio (Ctrl+C stops early).", sys.stdout)
            sys.stdout.flush()

        report, code = record_command(args.record, folder, on_start=announce)
        write_report(report, sys.stdout)
        return code
    if args.decode_wav is not None:
        return _decode_command(args.decode_wav, args.model_dir, args.out)
    if args.download_model:
        return model_download.download_command(folder=args.model_dir)
    if args.test_my_pc:
        return test_my_pc_command.command(sys.stdout, minutes=args.minutes, report=args.report)
    if args.read_selection is not None:
        return read_selection.read_selection_command(args.read_selection, sys.stdout)
    if args.check_clipboard_history:
        from realtime_subtitles.app import check_clipboard_history  # loads the WinRT bindings only when asked

        return check_clipboard_history.check_command(sys.stdout)
    from realtime_subtitles.app import gui

    code = gui.run_app()
    if code == gui.RESTART:  # Restart now: this copy has finished -- session stopped, hotkeys let go
        subprocess.Popen(restart_command(), close_fds=True)
        return 0
    return code


def restart_command() -> list[str]:
    """The app again: the installed exe, or this Python running the app's module from source."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, "-m", "realtime_subtitles.app.main"]


if __name__ == "__main__":
    raise SystemExit(main())
