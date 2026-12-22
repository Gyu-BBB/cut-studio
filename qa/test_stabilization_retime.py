import unittest
import stabilization

class StabilizationRetimeTests(unittest.TestCase):
    def test_reverse_requires_clearing_stabilization(self):
        clip = dict(kind='video', duration=1, sourceIn=0, assetId='fixture')
        state = dict(fps=30, sourceIn=0, assetId='fixture', offsets=[[0, 0]] * 30)
        self.assertEqual(stabilization.normalize(state, clip, 30), state)
        with self.assertRaises(ValueError):
            stabilization.normalize(state, dict(clip, reverseVideo=True), 30)
