"""The echo guard's cases (CA6; M3 gate), as one table."""

import pytest

from realtime_subtitles.pipeline.echo_guard import is_echo
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PC_AUDIO, RecognitionEvent

LONG_PC_LINE = "我们今天讨论一下这个项目的进度"


def pc(text: str, end: float) -> RecognitionEvent:
    return RecognitionEvent(FINAL, text, PC_AUDIO, end - 2.0, end, "")


def mic(text: str, end: float = 11.0) -> RecognitionEvent:
    return RecognitionEvent(FINAL, text, MICROPHONE, end - 1.5, end, "")


CASES = [
    # (case, microphone final, PC finals, open PC sentence, dropped)
    ("a duplicated microphone final", mic(LONG_PC_LINE), [pc(LONG_PC_LINE, 10.0)], "", True),
    ("a fragment of a longer PC sentence", mic("讨论一下这个项目"), [pc(LONG_PC_LINE, 10.0)], "", True),
    ("closes while its PC sentence is still open", mic("the next step is to ship"), [], "so the next step is to ship the build", True),
    ("a different sentence inside the same window", mic("我觉得这个方案可以"), [pc(LONG_PC_LINE, 10.0)], "", False),
    ("a short reply that also occurs inside a longer PC line", mic("好的"), [pc("好的我们开始今天的会议", 10.0)], "", False),
    ("a short PC line repeated whole", mic("好的"), [pc("好的", 10.0)], "", True),
    # around the edges of the rule
    ("one word heard differently is still a near repeat", mic("我们今天讨论一下这个项目的进步"), [pc(LONG_PC_LINE, 10.0)], "", True),
    ("a third of a short echo heard differently is still a repeat", mic("我们明天讨论两下那个项目之速度"), [pc(LONG_PC_LINE, 10.0)], "", True),
    ("over half of it heard differently is a line of its own", mic("你他明天讨论两下那个项目之速度"), [pc(LONG_PC_LINE, 10.0)], "", False),
    ("case and punctuation do not count", mic("so the next step is to ship"), [pc("So, the next step is to ship!", 10.0)], "", True),
    ("a PC final older than the window", mic(LONG_PC_LINE, end=16.0), [pc(LONG_PC_LINE, 10.0)], "", False),
    ("a PC final just inside the window", mic(LONG_PC_LINE, end=14.9), [pc(LONG_PC_LINE, 10.0)], "", True),
    ("a fragment spanning two PC finals", mic("项目的进度 and the next step"), [pc(LONG_PC_LINE, 8.0), pc("and the next step is to ship", 10.0)], "", True),
    ("a short final that is only part of the open sentence", mic("ship the build"), [], "so the next step is to ship the build", False),
    ("a short final matching the whole open sentence", mic("对对对"), [], "对对对", True),
    ("no PC text at all", mic(LONG_PC_LINE), [], "", False),
    ("a sentence the PC lines cut at a comma", mic("我们今天讨论一下这个项目的进度，然后决定下一步怎么做"),
     [pc("我们今天讨论一下这个项目的进度，", 9.0), pc("然后决定下一步怎么做。", 10.0)], "", True),
]


@pytest.mark.parametrize(("case", "final", "pc_finals", "pc_open", "dropped"), CASES, ids=[c[0] for c in CASES])
def test_echo_guard(case, final, pc_finals, pc_open, dropped):
    assert is_echo(final, pc_finals, pc_open) is dropped
