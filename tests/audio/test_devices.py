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
