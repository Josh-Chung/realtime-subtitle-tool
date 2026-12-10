"""Windows Core Audio, read on this PC (CA5; the M3 devices-untouched check).

These call every declared COM method at least once: a wrong GUID or slot
order fails here on the first run, never at random later.
"""

import ctypes
import struct
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Core Audio")

from realtime_subtitles.audio import core_audio  # noqa: E402


def test_propvariant_has_the_sdk_layout():
    assert ctypes.sizeof(core_audio.PROPVARIANT) == (24 if struct.calcsize("P") == 8 else 16)


def test_the_default_devices_are_among_the_active_ones():
    found = core_audio.run_on_com_thread(core_audio.endpoints)
    assert found.active
    assert found.default_output and found.default_input
    for endpoint_id in found.defaults:
        assert endpoint_id in found.active or endpoint_id == ""


def test_every_endpoint_id_string_is_freed(monkeypatch):
    freed = []
    real_free = core_audio._free_string
    monkeypatch.setattr(core_audio, "_free_string", lambda pointer: (freed.append(pointer), real_free(pointer)))
    found = core_audio.run_on_com_thread(core_audio.endpoints)
    assert len(freed) == len([endpoint for endpoint in found.defaults if endpoint]) + len(found.active)


def test_every_active_device_reads_its_name_format_and_volume():
    state = core_audio.run_on_com_thread(core_audio.audio_state)
    assert state.devices
    for device in state.devices:
        assert device.name
        channels, rate, bits = device.format_summary()
        assert 1 <= channels <= 32 and 8000 <= rate <= 768000 and bits in (8, 16, 24, 32)
        assert device.volume is None or 0.0 <= device.volume <= 1.0


def test_reading_twice_gives_the_same_state():
    first = core_audio.run_on_com_thread(core_audio.audio_state)
    assert core_audio.run_on_com_thread(core_audio.audio_state) == first
