"""Render real Apple-supplied EQ in a disposable process, never an external AU."""
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'native/apple_offline_eq_worker.swift'
RECIPE = {'schema': 'cut-studio.qa.apple-eq.v1', 'gainDb': 6, 'centerHz': 1000}
FRAMES = 24000
SAMPLE_RATE = 48000
TIMEOUT = 8
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}


class WorkerError(ValueError):
    pass


class BuiltinEQ:
    def __init__(self, scratch):
        self.scratch = scratch
        self.binary = scratch / 'apple_offline_eq_worker'
        subprocess.run(['/usr/bin/swiftc', '-module-cache-path', str(scratch / 'swift-cache'),
                        '-D', 'QA_FAILURE', '-O', str(SOURCE), '-o', str(self.binary)], cwd=scratch,
                       check=True, capture_output=True, timeout=90, env=ENV)

    def run(self, frames, gain, pcm, reject=False, center=1000):
        return subprocess.run([str(self.binary), '--frames', str(frames), '--gain-db', str(gain), '--center-hz', str(center),
                               '--qa-reject-result' if reject else '--render'],
                              input=pcm, capture_output=True, cwd=self.scratch,
                              env=ENV, timeout=TIMEOUT, check=False)

    def apply(self, recipe, pcm, reject=False):
        if (type(recipe) is not dict or recipe.keys() != RECIPE.keys()
                or recipe['schema'] != RECIPE['schema'] or type(recipe['gainDb']) is not int
                or recipe['gainDb'] not in (-6, 0, 6) or type(recipe['centerHz']) is not int
                or recipe['centerHz'] not in (250,1000,4000) or type(pcm) is not bytes
                or len(pcm) % 8 or not 8 <= len(pcm) <= FRAMES*8):
            raise WorkerError('invalid fixed EQ input')
        try:
            r = self.run(len(pcm)//8, recipe['gainDb'], pcm, reject=reject, center=recipe['centerHz'])
        except (OSError, subprocess.TimeoutExpired) as error:
            raise WorkerError('offline EQ worker failed') from error
        if r.returncode or len(r.stdout) != len(pcm) or r.stderr:
            raise WorkerError('offline EQ rejected output')
        if not all(math.isfinite(x) for x, in struct.iter_unpack('<f', r.stdout)):
            raise WorkerError('offline EQ rejected output')
        return r.stdout


def synthetic():
    def tone(hz, i):
        return math.sin(2 * math.pi * hz * i / SAMPLE_RATE)
    return b''.join(struct.pack('<ff', .1*tone(1000, i)+.06*tone(250, i),
                               .08*tone(1000, i)+.05*tone(4000, i)) for i in range(FRAMES))


def amplitude(pcm, hz, channel):
    start, stop = 4800, 24000
    sin, cos = 0., 0.
    for i in range(start, stop):
        value = struct.unpack_from('<f', pcm, i*8+channel*4)[0]
        theta = 2*math.pi*hz*i/SAMPLE_RATE
        sin += value*math.sin(theta)
        cos += value*math.cos(theta)
    return math.hypot(sin, cos)*2/(stop-start)


@unittest.skipUnless(sys.platform == 'darwin', 'Apple SDK required for actual offline unit')
class FixedAppleEQ(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix='cut-fixed-apple-eq-')
        cls.addClassCleanup(scratch.cleanup)
        cls.scratch = Path(scratch.name)
        cls.worker = BuiltinEQ(cls.scratch)
        cls.pcm = synthetic()

    def test_actual_pcm_boost_cut_and_flat(self):
        def response(output, hz, ch):
            return 20*math.log10(amplitude(output,hz,ch)/amplitude(self.pcm,hz,ch))
        for gain in (-6,0,6):
            with self.subTest(gain=gain):
                output=self.worker.apply(RECIPE|{'gainDb':gain},self.pcm)
                for hz,ch,expected,tol in [(1000,0,gain,.22),(1000,1,gain,.22),(250,0,0,.25),(4000,1,0,.25)]:
                    observed=response(output,hz,ch)
                    self.assertAlmostEqual(observed,expected,delta=tol,msg=str((gain,hz,ch,observed)))
                if gain==0:self.assertEqual(output,self.pcm)
                else:self.assertNotEqual(output,self.pcm)

    def test_native_low_and_high_bands_at_their_exact_center(self):
        for center,ch in [(250,0),(4000,1)]:
            for gain in (-6,6):
                output=self.worker.apply(RECIPE|{'gainDb':gain,'centerHz':center},self.pcm)
                with self.subTest(center=center,gain=gain):
                    observed=20*math.log10(amplitude(output,center,ch)/amplitude(self.pcm,center,ch))
                    reference=20*math.log10(amplitude(output,1000,ch)/amplitude(self.pcm,1000,ch))
                    self.assertAlmostEqual(observed,gain,delta=.22)
                    self.assertAlmostEqual(reference,0,delta=.25)
        invalid=self.worker.run(FRAMES,6,self.pcm,center=1200)
        self.assertEqual(invalid.returncode,64)
        self.assertFalse(invalid.stdout)

    def test_parameter_restore_replays_exact_pcm_with_fresh_worker(self):
        f=self.scratch/'fixed-recipe.json'
        stored=RECIPE|{'centerHz':4000}
        f.write_text(json.dumps(stored))
        output=self.worker.apply(stored,self.pcm)
        self.assertEqual(self.worker.apply(json.loads(f.read_bytes()),self.pcm),output)

    def test_invalid_contract_and_worker_result_are_not_adopted(self):
        for r, pcm in [(RECIPE|{'gainDb':True},self.pcm),(RECIPE|{'gainDb':1},self.pcm),
                       (RECIPE|{'name':'not a field'},self.pcm),(RECIPE,b'a')]:
            with self.assertRaisesRegex(WorkerError,'invalid'):
                self.worker.apply(r,pcm)
        for input in (b'1234567',b'123456789',struct.pack('<ff',float('nan'),0)):
            result=self.worker.run(1,6,input)
            self.assertEqual(result.returncode,64)
            self.assertFalse(result.stdout)
        snapshot=self.scratch/'synthetic-project.json'
        snapshot.write_text('{"qa":true}')
        before=snapshot.read_bytes()
        good=self.worker.apply(RECIPE,self.pcm)
        rejected=self.worker.run(FRAMES,6,self.pcm,reject=True)
        self.assertEqual(rejected.returncode,70)
        self.assertEqual(rejected.stdout,good)
        with self.assertRaisesRegex(WorkerError,'rejected'):
            self.worker.apply(RECIPE,self.pcm,reject=True)
        self.assertEqual(snapshot.read_bytes(),before)
        self.assertEqual(self.worker.apply(RECIPE,self.pcm),good)


if __name__ == '__main__':
    unittest.main()
