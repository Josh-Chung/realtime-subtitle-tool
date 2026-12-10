"""Finding a device by name, not by index (CA1)."""

from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, find_device

INTERFACE = "Analogue 1 + 2 (Interface)"


def microphones_after_a_headset_is_plugged_in():
    # Windows renumbers devices: the interface moved from index 2 to 3.
    return [
        AudioDevice("Headset Microphone (USB)", INPUT, 1, 48000, False, 1),
        AudioDevice("Microphone Array (Laptop)", INPUT, 2, 48000, False, 2),
        AudioDevice(INTERFACE, INPUT, 2, 48000, True, 3),
        AudioDevice("Speakers (Interface) [Loopback]", LOOPBACK, 2, 48000, True, 4),
    ]


def test_a_saved_microphone_is_found_by_name_after_its_index_changes():
    device = find_device(microphones_after_a_headset_is_plugged_in(), INPUT, INTERFACE)
    assert device is not None and device.index == 3


def test_an_empty_name_means_the_windows_default_of_that_kind():
    devices = microphones_after_a_headset_is_plugged_in()
    assert find_device(devices, INPUT, "").name == INTERFACE
    assert find_device(devices, LOOPBACK, "").index == 4


def test_a_loopback_device_is_named_without_the_loopback_suffix():
    device = find_device(microphones_after_a_headset_is_plugged_in(), LOOPBACK, "Speakers (Interface)")
    assert device is not None and device.index == 4


def test_a_saved_device_that_is_gone_is_not_swapped_for_another():
    assert find_device(microphones_after_a_headset_is_plugged_in(), INPUT, "Old Microphone") is None


class FakePortAudio:
    """Just enough of a PyAudio instance for listing: one microphone, one loopback."""

    terminated = False

    def get_host_api_info_by_type(self, kind):
        return {"index": 0, "deviceCount": 2, "defaultInputDevice": 0}

    def get_default_wasapi_loopback(self):
        return {"index": 1}

    def get_device_info_by_host_api_device_index(self, api, position):
        return [
            {"index": 0, "name": INTERFACE, "isLoopbackDevice": False, "maxInputChannels": 2, "defaultSampleRate": 48000.0},
            {"index": 1, "name": "Speakers (Interface) [Loopback]", "isLoopbackDevice": True, "maxInputChannels": 2, "defaultSampleRate": 48000.0},
        ][position]

    def terminate(self):
        self.terminated = True


def test_listing_through_a_running_portaudio_leaves_it_running():
    from realtime_subtitles.audio.devices import list_wasapi_devices

    audio = FakePortAudio()
    devices = list_wasapi_devices(audio)
    assert [(device.display_name, device.kind, device.is_default) for device in devices] == [
        (INTERFACE, INPUT, True), ("Speakers (Interface)", LOOPBACK, True)]
    assert not audio.terminated
