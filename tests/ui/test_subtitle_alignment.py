"""Every subtitle line of both sources starts on one left edge, and a growing partial stays where it is (H3, the M5 gate)."""

import pytest

from realtime_subtitles.pipeline.coordinator import TRANSLATED
from realtime_subtitles.recognition.engine import MICROPHONE, PARTIAL, PC_AUDIO, SHORT_LABELS, RecognitionEvent
from tests.ui.test_subtitle_window import FIRST, glide_window, line, picture, show  # noqa: F401 (a fixture)

LONG = ("我觉得可以，不过在改任何一行代码之前，我们先写一个很小的测试，看着它失败，然后再动手，这样每一步都有依据，"
        "以后谁来接手都能看明白当时为什么要这样做")
SPOKEN = {PC_AUDIO: ["and the", "and the first step is to write"], MICROPHONE: ["我觉得", "我觉得可以先这样"]}


@pytest.mark.parametrize("marks", [True, False], ids=["marks shown", "marks hidden"])
def test_original_translation_and_partial_lines_of_both_sources_share_one_left_edge(glide_window, qapp, marks):  # noqa: F811
    painted, paint = [], glide_window._paint_words

    def spy(painter, origin, font, words, color):
        if words not in SHORT_LABELS.values():  # a mark's own label sits inside its box
            painted.append((words, round(origin.x(), 1)))
        paint(painter, origin, font, words, color)

    glide_window._paint_words = spy
    glide_window.set_show_source_marks(marks)
    show(glide_window, FIRST, line(2, LONG, MICROPHONE, translation="I think it works.", status=TRANSLATED))
    edges = set()
    for step in range(2):  # both partials, then both grown
        show(glide_window, *[RecognitionEvent(PARTIAL, texts[step], source, 9.0, 10.0 + step, "")
                             for source, texts in SPOKEN.items()])
        painted.clear()
        picture(glide_window, qapp)
        words = [text for text, _ in painted]
        assert {FIRST.final.text, FIRST.translation, "I think it works.", *(texts[step] for texts in SPOKEN.values())} \
            <= set(words), words
        assert len(words) >= 7, words  # the long line took two rows or more
        edges |= {x for _, x in painted}
    assert len(edges) == 1, edges  # every row, before and after the partials grew
