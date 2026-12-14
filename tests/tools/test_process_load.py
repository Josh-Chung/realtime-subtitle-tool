"""Each program's CPU use during a timing run (phase-2-execution.md Step 3: a session another program slowed)."""

import os
import time

from process_load import OWN, ProcessLoad, process_times


def test_each_sample_keeps_the_busiest_programs_by_their_share_of_all_cores():
    reads = iter([{1: ("a.exe", 0.0), 2: ("python.exe", 0.0), 3: ("c.exe", 0.0)},
                  {1: ("a.exe", 4.0), 2: ("python.exe", 1.0), 3: ("c.exe", 0.0), 4: ("new.exe", 9.0)}])
    load = ProcessLoad(read=lambda: next(reads), cores=4, kept=2, own_pid=2)
    load.sample(0.0)
    load.sample(5.0)
    # 4 s of CPU in 5 s on 4 cores is 20%; one that started since the last sample has no share yet
    assert load.samples == [{"at": 5.0, "busiest": [["a.exe", 20.0], [OWN, 5.0]]}]


def test_a_process_id_used_again_by_another_program_starts_afresh():
    reads = iter([{1: ("a.exe", 50.0)}, {1: ("b.exe", 2.0)}])
    load = ProcessLoad(read=lambda: next(reads), cores=1, kept=3, own_pid=0)
    load.sample(0.0)
    load.sample(1.0)
    assert load.samples == [{"at": 1.0, "busiest": []}]


def test_the_busiest_programs_while_a_stream_fell_behind_are_averaged_over_that_stretch():
    load = ProcessLoad(read=dict, cores=1, every=5.0)
    load.samples = [{"at": 5.0, "busiest": [["a", 20.0]]}, {"at": 10.0, "busiest": [["a", 40.0], ["b", 10.0]]},
                    {"at": 20.0, "busiest": [["c", 90.0]]}]
    # a sample covers the 5 s before it, so the one at 10 s still counts for a stretch ending at 6 s
    assert load.busiest_during(4.0, 6.0) == [["a", 30.0], ["b", 5.0]]


def test_it_samples_in_the_background_until_stopped():
    load = ProcessLoad(every=0.05)
    load.start(time.monotonic, time.monotonic())
    time.sleep(0.3)
    load.stop()
    assert load.samples and all(isinstance(name, str) for s in load.samples for name, _ in s["busiest"])


def test_windows_gives_this_process_its_name_and_cpu_time():
    name, seconds = process_times()[os.getpid()]
    assert name.lower().endswith(".exe") and seconds >= 0.0
