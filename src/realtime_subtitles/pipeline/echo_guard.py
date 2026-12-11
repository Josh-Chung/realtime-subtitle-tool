"""Echo guard (CA6): drop a microphone final that repeats recent PC audio.

With speakers, the microphone hears the PC audio again. A microphone final
counts as an echo when it nearly repeats PC text from the last few seconds,
measured as containment: one minus the edit distance between the final and
its best-matching stretch of the PC text, over the final's length. Lengths
are in units -- each English word and each Chinese character is one, as in
translation.md TR3.

A short final (a reply such as 好的) is more likely the user than an echo,
so it is dropped only when it matches a whole PC line, never a fragment.
"""

from dataclasses import dataclass

from realtime_subtitles.pipeline.stumbles import TOKEN
from realtime_subtitles.recognition.engine import RecognitionEvent


@dataclass(frozen=True)
class EchoGuardSettings:
    """The Settings Contract's values (row 9), tuned on a speakers-on recording (docs/pc-test-report.md)."""

    min_similarity: float = 0.6
    window_seconds: float = 5.0
    short_final_units: int = 4


def _units(text: str) -> list[str]:
    return [unit.lower() for unit in TOKEN.findall(text)]


def _edit_distance(needle: list[str], haystack: list[str], anywhere: bool) -> int:
    """Edits that turn needle into haystack, or into its closest stretch when anywhere."""
    previous = [0 if anywhere else j for j in range(len(haystack) + 1)]
    for i, unit in enumerate(needle, 1):
        current = [i]
        for j, other in enumerate(haystack, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (unit != other)))
        previous = current
    return min(previous) if anywhere else previous[-1]


def is_echo(mic_final: RecognitionEvent, pc_finals: list[RecognitionEvent], pc_open: str,
            settings: EchoGuardSettings = EchoGuardSettings()) -> bool:
    """True when the microphone final repeats recent PC text: never show, translate or save it.

    pc_finals are the PC finals so far, oldest first; pc_open is the open PC
    sentence's current partial, "" when none (a microphone final can close
    before the PC sentence it repeats).
    """
    units = _units(mic_final.text)
    if not units:
        return False
    recent = [event.text for event in pc_finals if event.end >= mic_final.end - settings.window_seconds]
    lines = [line for line in map(_units, recent + [pc_open]) if line]

    def similar(distance: int) -> bool:
        return 1 - distance / len(units) >= settings.min_similarity

    if len(units) < settings.short_final_units:
        return any(similar(_edit_distance(units, line, anywhere=False)) for line in lines)
    return bool(lines) and similar(_edit_distance(units, [unit for line in lines for unit in line], anywhere=True))
