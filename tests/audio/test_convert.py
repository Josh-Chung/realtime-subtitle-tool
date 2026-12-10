"""Conversion of a device's audio to the recognizer's 16 kHz mono (CA2, CA3)."""

import tracemalloc

import numpy as np

from realtime_subtitles.audio import convert


def interleave(*channels):
    """Frames as a device delivers them: one sample per channel, in turn."""
    return np.column_stack(channels).astype(np.float32).ravel()


VOICE = [0.5, -0.5, 0.25, -0.25]
QUIET = [0.0, 0.0, 0.0, 0.0]


def test_input_1_takes_channel_1_only():
    mono = convert.to_mono(interleave(VOICE, QUIET), channels=2, choice=convert.INPUT_1)
    assert np.array_equal(mono, np.float32(VOICE))


def test_input_2_takes_channel_2_only():
    mono = convert.to_mono(interleave(QUIET, VOICE), channels=2, choice=convert.INPUT_2)
    assert np.array_equal(mono, np.float32(VOICE))


def test_both_mixes_inputs_1_and_2():
    mono = convert.to_mono(interleave(VOICE, VOICE), channels=2, choice=convert.BOTH)
    assert np.allclose(mono, VOICE)


def test_all_channels_mixes_pc_audio_left_and_right():
    mono = convert.to_mono(interleave([1.0, 0.0], [0.0, 1.0]), channels=2, choice=convert.ALL_CHANNELS)
    assert np.allclose(mono, [0.5, 0.5])


def test_a_one_channel_microphone_uses_its_only_channel_for_any_choice():
    mono = convert.to_mono(np.float32(VOICE), channels=1, choice=convert.INPUT_2)
    assert np.array_equal(mono, np.float32(VOICE))


def tone(frequency, rate, seconds=1.0):
    t = np.arange(int(rate * seconds)) / rate
    return (0.5 * np.sin(2 * np.pi * frequency * t)).astype(np.float32)


def resample_all(samples, rate):
    resampler = convert.Resampler(rate)
    return np.concatenate([resampler.process(samples), resampler.flush()])


def peak_frequency(samples, rate):
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return np.fft.rfftfreq(len(samples), 1 / rate)[np.argmax(spectrum)]


def rms(samples):
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))


def test_one_second_at_48_khz_becomes_one_second_at_16_khz():
    assert len(resample_all(tone(440, 48000), 48000)) == 16000


def test_one_second_at_44_1_khz_becomes_one_second_at_16_khz():
    assert len(resample_all(tone(440, 44100), 44100)) == 16000


def test_a_speech_tone_keeps_its_pitch_and_level():
    out = resample_all(tone(440, 48000), 48000)
    assert abs(peak_frequency(out, 16000) - 440) <= 2
    assert abs(rms(out[800:-800]) - rms(tone(440, 48000))) < 0.02 * rms(tone(440, 48000))


def test_sound_above_8_khz_is_filtered_out_not_folded_down():
    out = resample_all(tone(10000, 48000), 48000)
    assert rms(out) < 0.02 * rms(tone(10000, 48000))


def test_chunk_by_chunk_matches_all_at_once():
    samples = tone(440, 48000) + tone(3000, 48000) * 0.3
    resampler = convert.Resampler(48000)
    chunks, start = [], 0
    for size in [1, 479, 4800, 13, 9600, 7, 31100]:
        chunks.append(resampler.process(samples[start : start + size]))
        start += size
    chunks.append(resampler.process(samples[start:]))
    chunks.append(resampler.flush())
    assert np.allclose(np.concatenate(chunks), resample_all(samples, 48000), atol=1e-6)


def test_a_whole_recording_at_once_needs_little_memory():
    resampler = convert.Resampler(48000)
    one_minute = np.zeros(48000 * 60, dtype=np.float32)  # 11 MB
    tracemalloc.start()
    try:
        resampler.process(one_minute)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 64 * 2**20


def test_16_khz_input_passes_through_unchanged():
    samples = tone(440, 16000)
    assert np.array_equal(resample_all(samples, 16000), samples)
