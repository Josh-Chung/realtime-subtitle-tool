"""Run the PC test (audio-and-recognition.md RE4).

    python -m realtime_subtitles.pctest [--minutes 10] [--fast]
        [--own-speech WAV --own-reference SCRIPT] [--pc-audio WAV [--pc-reference TXT]]
        [--shared-too]

Each candidate on the shortlist runs in its own process, so its peak memory
and CPU load are its own. The microphone stream plays your own recording (if
given) and then the ASCEND slice; the PC-audio stream plays your PC-audio
recording, or the ASCEND slice without one. --shared-too adds a run of the
default model loaded once and shared by both streams (a CA1 deviation Josh
decides on after the gate run); RE4's rule chooses among the normal runs.
Results are saved in the data folder's pc-test/, never in the repository.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

from realtime_subtitles.audio.convert import ALL_CHANNELS, Resampler, to_mono
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.pctest import speed
from realtime_subtitles.pctest.runner import Outcome, TestItem, decide, reference_from_script, run_candidate
from realtime_subtitles.pctest.scoring import Score
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.recognition.sherpa_engine import DEFAULT_THREADS, create_engines

CHUNK_SECONDS = 0.48  # RE2's smallest chunk, as the app uses
SLICE = Path("test-sets") / "ascend-slice"


def _read_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError(f"{path.name}: only 16-bit PCM WAV is supported")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        resampler = Resampler(wav.getframerate())
        mono = to_mono(samples, wav.getnchannels(), ALL_CHANNELS)
    return np.concatenate([resampler.process(mono), resampler.flush()])


def _streams(args) -> dict[str, list[TestItem]]:
    folder = data_root() / SLICE
    lines = (folder / "references.tsv").read_text(encoding="utf-8").splitlines()
    ascend = TestItem("ascend", _read_16k(folder / "ascend-slice.wav"), "\n".join(line.split("\t", 3)[3] for line in lines))
    microphone = [ascend]
    if args.own_speech:
        reference = reference_from_script(args.own_reference.read_text(encoding="utf-8"))
        microphone.insert(0, TestItem("own-speech", _read_16k(args.own_speech), reference))
    pc_audio = [ascend]
    if args.pc_audio:
        reference = args.pc_reference.read_text(encoding="utf-8") if args.pc_reference else None
        pc_audio = [TestItem("pc-audio", _read_16k(args.pc_audio), reference)]
    return {PC_AUDIO: pc_audio, MICROPHONE: microphone}


def _run_one(args) -> dict:
    """One candidate, in this process: load, run both streams, measure."""
    streams = _streams(args)
    started = time.perf_counter()
    engines = create_engines(args.one, list(streams), args.threads, shared=args.shared)
    load_seconds = time.perf_counter() - started
    memory_after_load = speed.peak_memory_bytes()
    wall, cpu = time.perf_counter(), time.process_time()
    result = run_candidate(engines, streams, args.minutes * 60, CHUNK_SECONDS, paced=not args.fast)
    wall, cpu = time.perf_counter() - wall, time.process_time() - cpu
    return {
        "candidate": f"{args.one}, shared" if args.shared else args.one,
        "shared": args.shared,
        "threads": args.threads,
        "chunk_seconds": CHUNK_SECONDS,
        "minutes": args.minutes,
        "paced": not args.fast,
        "load_seconds": round(load_seconds, 2),
        "memory_after_load_mb": round(memory_after_load / 2**20),
        "peak_memory_mb": round(speed.peak_memory_bytes() / 2**20),
        "cpu_percent": round(speed.cpu_percent(cpu, wall, os.cpu_count()), 1),
        "streams": {
            source: {"real_time_factor": round(s.real_time_factor, 3), "max_lag_seconds": round(s.max_lag_seconds, 2), "audio_seconds": round(s.audio_seconds, 1)}
            for source, s in result.speed.items()
        },
        "scores": {name: {"errors": s.errors, "tokens": s.reference_tokens, "rate": round(s.rate, 4)} for name, s in result.scores.items()},
    }


def _outcome(result: dict) -> Outcome:
    total = sum((Score(s["errors"], s["tokens"]) for s in result["scores"].values()), Score(0, 0))
    worst = max(s["real_time_factor"] for s in result["streams"].values())
    return Outcome(worst, total.rate)


def _table(results: list[dict]) -> str:
    names = sorted({name for r in results for name in r["scores"]})
    head = ["candidate", "mixed error rate"] + names + ["RTF PC audio", "RTF microphone", "worst lag s", "CPU %", "peak MB"]
    rows = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in results:
        o = _outcome(r)
        per_item = [f"{r['scores'][n]['rate']:.1%}" if n in r["scores"] else "--" for n in names]
        lag = max(s["max_lag_seconds"] for s in r["streams"].values())
        cells = [r["candidate"], f"{o.mixed_error_rate:.1%}"] + per_item
        cells += [f"{r['streams'][PC_AUDIO]['real_time_factor']:.3f}", f"{r['streams'][MICROPHONE]['real_time_factor']:.3f}", f"{lag:.2f}", f"{r['cpu_percent']:.0f}", str(r["peak_memory_mb"])]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m realtime_subtitles.pctest", description="Choose the recognition model on this PC (RE4).")
    parser.add_argument("--minutes", type=float, default=10, help="length of each stream (default: 10)")
    parser.add_argument("--fast", action="store_true", help="feed audio as fast as possible instead of at the live pace")
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS, help="threads per recognizer")
    parser.add_argument("--candidates", help="comma-separated model keys (default: the shortlist)")
    parser.add_argument("--own-speech", type=Path, help="your microphone recording (WAV)")
    parser.add_argument("--own-reference", type=Path, help="the reading script, as you actually read it")
    parser.add_argument("--pc-audio", type=Path, help="your PC-audio recording (WAV)")
    parser.add_argument("--pc-reference", type=Path, help="what the PC audio says (UTF-8 text); without it, PC audio is load only")
    parser.add_argument("--shared-too", action="store_true", help="also run the default model shared by both streams")
    parser.add_argument("--one", help=argparse.SUPPRESS)
    parser.add_argument("--shared", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.own_speech and not args.own_reference:
        parser.error("--own-speech needs --own-reference")
    if args.one:
        args.json.write_text(json.dumps(_run_one(args), ensure_ascii=False, indent=1), encoding="utf-8")
        return 0
    passthrough = [a for a in (argv if argv is not None else sys.argv[1:]) if a != "--shared-too"]
    keys = args.candidates.split(",") if args.candidates else models.shortlist()
    default = models.load_model_spec().key
    jobs = [(key, []) for key in keys] + ([(default, ["--shared"])] if args.shared_too else [])
    results = []
    with tempfile.TemporaryDirectory() as scratch:
        for key, extra in jobs:
            label = f"{key}{', shared' if extra else ''}"
            out = Path(scratch) / f"{key}{'-shared' if extra else ''}.json"
            print(f"{label}: running {args.minutes:g} min per stream ...", flush=True)
            done = subprocess.run([sys.executable, "-m", "realtime_subtitles.pctest", *passthrough, "--one", key, *extra, "--json", str(out)])
            if done.returncode != 0 or not out.is_file():
                print(f"{label}: FAILED (exit code {done.returncode})", flush=True)
                continue
            results.append(json.loads(out.read_text(encoding="utf-8")))
    if not results:
        return 1
    folder = data_root() / "pc-test"
    folder.mkdir(parents=True, exist_ok=True)
    saved = folder / f"results-{time.strftime('%Y-%m-%d_%H-%M-%S')}.json"
    saved.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(_table(results))
    winner = decide({r["candidate"]: _outcome(r) for r in results if not r["shared"]}, default=default)
    print(f"RE4 decision rule: {winner or 'no candidate passed the speed bar -- escalate'}")
    print(f"saved: {saved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
