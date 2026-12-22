"""Deterministic grayscale fixtures before codec/real-camera QA."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import mask_tracking as tracker


def raster(cx, cy, *, empty=False):
    data = bytearray([26]) * (tracker.W * tracker.H)
    if not empty:
        # Sparse sampling at radius 3 sees only odd/odd offsets.
        for dx, dy, shade in ((0, -2, 255), (-2, 0, 208), (1, 0, 180),
                              (0, 0, 240), (0, 2, 123), (2, 1, 240)):
            data[(cy + dy) * tracker.W + cx + dx] = shade
    return bytes(data)


class TranslationSeed(unittest.TestCase):
    def run_track(self, frames):
        with patch.object(tracker.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout=b''.join(frames))):
            return tracker.track('unused', 'unused', [], 0, 1, 60 / (tracker.W - 1), 38 / (tracker.H - 1), .06, .10)

    def test_sparse_phase_keeps_verified_motion(self):
        positions = [(60, 38), (62, 38), (64, 40), (66, 40), (68, 42), (70, 42)]
        actual = self.run_track([raster(*point) for point in positions])
        self.assertEqual([(round(k['x'] * (tracker.W - 1)), round(k['y'] * (tracker.H - 1))) for k in actual], positions)

    def test_blank_and_lost_target_abstain(self):
        with self.assertRaisesRegex(ValueError, '추적 단서가 부족'):
            self.run_track([raster(60, 38, empty=True)] * 6)
        with self.assertRaisesRegex(ValueError, '추적 단서가 부족'):
            self.run_track([raster(60, 38)] + [raster(60, 38, empty=True)] * 5)
