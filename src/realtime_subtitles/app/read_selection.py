"""--read-selection: read the text selected in another program, a few times (#7, F1's probe).

The user gets a few seconds to switch to a program and select text; then the
selection is read through UI Automation, ATTEMPTS times, GAP_SECONDS apart,
each with the product's own time limit. A Chromium-based program (Discord,
say) may build its accessibility tree only once something asks, so a later
attempt can succeed where the first did not. Each attempt is printed;
nothing is copied, pressed or saved.
"""

import time
from functools import partial

from realtime_subtitles.lookup import selection

ATTEMPTS = 3
GAP_SECONDS = 0.5


def read_selection_command(seconds: float, out, sleep=time.sleep,
                           read=partial(selection.read_selection, retries=0)) -> int:
    """Wait, read the selection ATTEMPTS times; 0 if any attempt read text, otherwise 1.

    Each attempt is one reading, without the product's retries, so a first
    reading that finds nothing still shows.
    """
    out.write(f"Select some text in another program now; reading it in {seconds:g} s ...\n")
    out.flush()
    sleep(seconds)
    found = False
    for attempt in range(1, ATTEMPTS + 1):
        if attempt > 1:
            sleep(GAP_SECONDS)
        began = time.perf_counter()
        reading = read()
        took = round((time.perf_counter() - began) * 1000)
        program = reading.program or "an unnamed program"
        found_text = f": {len(reading.text)} characters: {reading.text}" if reading.outcome == selection.READ else ""
        out.write(f"Attempt {attempt}: {program} -- {reading.outcome}{found_text} ({took} ms)\n")
        found = found or reading.outcome == selection.READ
    return 0 if found else 1
