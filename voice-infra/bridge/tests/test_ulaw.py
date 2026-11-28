import audioop  # removed in Python 3.13; used here only as the independent oracle

import numpy as np

from bridge.ulaw import ulaw_decode, ulaw_encode

ALL_INT16 = np.arange(-32768, 32768, dtype=np.int16)
ALL_CODES = bytes(range(256))


def test_encode_matches_audioop_for_every_int16_sample():
    assert ulaw_encode(ALL_INT16) == audioop.lin2ulaw(ALL_INT16.tobytes(), 2)


def test_decode_matches_audioop_for_every_code():
    expected = np.frombuffer(audioop.ulaw2lin(ALL_CODES, 2), dtype=np.int16)
    np.testing.assert_array_equal(ulaw_decode(ALL_CODES), expected)


def test_decode_returns_int16_samples_one_per_byte():
    frame = ulaw_decode(bytes(160))
    assert frame.dtype == np.int16
    assert frame.shape == (160,)


def test_round_trip_of_a_tone_stays_within_ulaw_quantization_error():
    t = np.arange(8000) / 8000
    tone = (8000 * np.sin(2 * np.pi * 440 * t)).astype(np.int16)
    restored = ulaw_decode(ulaw_encode(tone)).astype(np.int32)
    error = np.abs(restored - tone.astype(np.int32))
    assert error.max() <= 256
