"""Restarting PortAudio safely when devices change (CA5)."""

import threading
import time

import numpy as np
import pytest

from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, DeviceMissing
from realtime_subtitles.audio.host import AudioHost, DevicesChanged

INTERFACE = AudioDevice("Analogue 1 + 2 (Interface)", INPUT, 2, 48000, True, 1)
SPEAKERS = AudioDevice("Speakers (Interface) [Loopback]", LOOPBACK, 2, 48000, True, 2)
HEADSET = AudioDevice("Headset Microphone (USB)", INPUT, 1, 48000, False, 3)


class World:
    """PortAudio instances, device lists and streams, recording what happens in order."""

    def __init__(self, *device_lists):
        self.device_lists, self.events, self.instances = list(device_lists), [], 0
        self.read_seconds = 0.0

    def start_portaudio(self):
        self.instances += 1
        number = self.instances
        world = self

        class Audio:
            def terminate(self):
                world.events.append(f"terminate {number}")

        self.events.append(f"start {number}")
        return Audio()

    def list_devices(self, audio):
        self.events.append("list")
        return self.device_lists.pop(0) if len(self.device_lists) > 1 else self.device_lists[0]

    def open_stream(self, audio, device):
        world = self

        class Stream:
            def __init__(self):
                self.device, self.closes = device, 0

            def read_ready(self):
                world.events.append(f"read {device.display_name} begins")
                time.sleep(world.read_seconds)
                world.events.append(f"read {device.display_name} ends")
                return np.zeros(0, np.float32)

            def close(self):
                self.closes += 1
                world.events.append(f"close {device.display_name}")

        self.events.append(f"open {device.display_name}")
        return Stream()


def host_in(world: World) -> AudioHost:
    return AudioHost(world.start_portaudio, world.list_devices, world.open_stream)


def test_a_device_is_opened_by_name_from_the_hosts_list():
    host = host_in(World([INTERFACE, SPEAKERS]))
    assert host.opener(INPUT, INTERFACE.name)().device == INTERFACE
    assert host.opener(LOOPBACK)().device == SPEAKERS  # "" is Windows' default
    with pytest.raises(DeviceMissing):
        host.opener(INPUT, HEADSET.name)()


def test_restart_closes_every_stream_before_portaudio_stops_then_lists_the_devices_afresh():
    world = World([INTERFACE, SPEAKERS])
    host = host_in(world)
    host.opener(INPUT, INTERFACE.name)()
    host.opener(LOOPBACK)()
    world.events.clear()
    host.restart()
    assert sorted(world.events[:2]) == sorted([f"close {INTERFACE.display_name}", f"close {SPEAKERS.display_name}"])
    assert world.events[2:] == ["terminate 1", "start 2", "list"]


def test_a_stream_closed_by_a_restart_says_so_on_its_next_read_and_closes_only_once():
    world = World([INTERFACE])
    host = host_in(world)
    stream = host.opener(INPUT, INTERFACE.name)()
    host.restart()
    with pytest.raises(DevicesChanged):
        stream.read_ready()
    stream.close()
    assert world.events.count(f"close {INTERFACE.display_name}") == 1


def test_a_device_plugged_in_is_found_after_the_restart():
    host = host_in(World([INTERFACE], [INTERFACE, HEADSET]))
    with pytest.raises(DeviceMissing):
        host.opener(INPUT, HEADSET.name)()
    host.restart()
    assert host.opener(INPUT, HEADSET.name)().device == HEADSET


def test_a_read_in_progress_ends_before_the_restart_closes_its_stream():
    world = World([INTERFACE])
    world.read_seconds = 0.2
    host = host_in(world)
    stream = host.opener(INPUT, INTERFACE.name)()
    reader = threading.Thread(target=stream.read_ready)
    reader.start()
    time.sleep(0.05)
    host.restart()
    reader.join()
    name = INTERFACE.display_name
    assert world.events.index(f"read {name} ends") < world.events.index(f"close {name}") < world.events.index("terminate 1")


def test_close_releases_every_stream_and_portaudio():
    world = World([INTERFACE, SPEAKERS])
    host = host_in(world)
    host.opener(INPUT, INTERFACE.name)()
    host.close()
    assert world.events[-2:] == [f"close {INTERFACE.display_name}", "terminate 1"]
