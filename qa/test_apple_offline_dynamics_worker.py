"""Run only against the fixed source compiled explicitly in a disposable directory."""
import math
import os
import struct
import subprocess
import unittest


@unittest.skipUnless(os.getenv("CUT_STUDIO_QA_DYNAMICS_WORKER"), "optional local SDK proof")
class DynamicsProof(unittest.TestCase):
    def render(self, values, threshold=-25, **kw):
        return subprocess.run(
            [os.environ["CUT_STUDIO_QA_DYNAMICS_WORKER"], "--frames", str(len(values) // 2),
             "--threshold-db", str(threshold), "--render"],
            input=struct.pack(f"<{len(values)}f", *values), capture_output=True, timeout=8, **kw)

    def test_sample_alignment_preserves_both_endpoints(self):
        samples = [.02, 0] + [0.] * 2044 + [0, .02]
        out = self.render(samples, check=True)
        self.assertFalse(out.stderr)
        self.assertEqual(len(out.stdout), 8192)
        values = struct.unpack("<2048f", out.stdout)
        self.assertAlmostEqual(values[0], .02, places=7)
        self.assertAlmostEqual(values[-1], .02, places=7)
        self.assertEqual(set(values[1:-1]), {0.})

    def test_nonlinear_gain_and_repeatability(self):
        count = 96000
        left = [(.02 if i < 24000 or i >= 72000 else .65) * math.sin(i * math.tau / 48)
                for i in range(count)]
        samples = [s for v in left for s in (v, v / 2)]
        def tone(values, a, b):
            return complex(sum(values[i] * math.cos(i * math.tau / 48) for i in range(a, b)),
                           sum(values[i] * math.sin(i * math.tau / 48) for i in range(a, b)))
        for threshold, expected in [(-15, -4.77), (-25, -14.20), (-35, -24.02)]:
            with self.subTest(threshold=threshold):
                out = self.render(samples, threshold, check=True)
                self.assertFalse(out.stderr)
                self.assertEqual(out.stdout, self.render(samples, threshold, check=True).stdout)
                left_out = struct.unpack(f"<{count * 2}f", out.stdout)[::2]
                for a, b, target in [(4000, 20000, 0), (29000, 69000, expected), (84000, 95000, 0)]:
                    gain = tone(left_out, a, b) / tone(left, a, b)
                    self.assertAlmostEqual(20 * math.log10(abs(gain)), target, delta=.35)
                    self.assertAlmostEqual(math.atan2(gain.imag, gain.real), 0, delta=.015)

    def test_refuses_unknown_recipe_and_nonfinite_input_without_output(self):
        for samples, threshold in [([0., 0.], -24), ([float("nan"), 0.], -25), ([1.01, 0.], -25)]:
            result = self.render(samples, threshold)
            self.assertEqual(result.returncode, 64)
            self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
