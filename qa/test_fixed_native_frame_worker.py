"""QA-only process boundary MVP; this module is not imported by the editor."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

FIXED_SOURCE = Path(__file__).resolve().parent / 'fixtures/fixed_red_invert_worker.c'
MAX_EDGE = 64
TIMEOUT_SECONDS = 2
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}


class WorkerFailed(ValueError):
    pass


class ScratchWorker:
    def __init__(self, scratch):
        self.scratch = scratch
        self.binary = scratch / 'fixed_red_invert_worker'
        subprocess.run(['/usr/bin/clang', '-std=c17', '-O2', '-Wall', '-Wextra', '-Werror',
                        str(FIXED_SOURCE), '-o', str(self.binary)], cwd=scratch, check=True,
                       capture_output=True, timeout=30, env=ENV)

    def _run(self, width, height, frame, *, reject=False):
        # No generic command, plugin metadata, paths, environment or stream
        # routing come from the input frame. Compiler and source are fixed.
        return subprocess.run([str(self.binary), '--rgb8-width', str(width), '--rgb8-height',
                               str(height), '--qa-reject-result' if reject else '--transform'],
                              input=frame, capture_output=True, env=ENV, cwd=self.scratch,
                              timeout=TIMEOUT_SECONDS, check=False)

    def apply(self, *, width, height, rgb8, reject=False):
        if (type(width) is not int or not 1 <= width <= MAX_EDGE or type(height) is not int
                or not 1 <= height <= MAX_EDGE or type(rgb8) is not bytes or len(rgb8) != width * height * 3):
            raise WorkerFailed('invalid rgb8 size')
        try:
            result = self._run(width, height, rgb8, reject=reject)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise WorkerFailed('worker did not complete') from error
        if result.returncode != 0 or len(result.stdout) != len(rgb8) or result.stderr:
            raise WorkerFailed('worker output not committed')
        return result.stdout


@unittest.skipUnless(sys.platform == 'darwin', 'Apple SDK test-only prototype')
class WorkerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix='cut-fixed-native-frame-')
        cls.addClassCleanup(scratch.cleanup)
        cls.scratch = Path(scratch.name)
        cls.worker = ScratchWorker(cls.scratch)

    def test_exact_channel_transform_and_max_frame(self):
        cases = (bytes([0,50,255,255,10,42,13,154,210,137,199,88]), bytes(range(256))*48)
        for frame, (width, height) in zip(cases, [(2,2),(64,64)], strict=True):
            expected = bytes(255-b if i%3==0 else b for i,b in enumerate(frame))
            self.assertEqual(self.worker.apply(width=width,height=height,rgb8=frame),expected)
            self.assertNotEqual(frame, expected)

    def test_nonzero_exit_discards_complete_candidate_without_project_changes(self):
        original = bytes([5,20,30])
        expected = bytes([250,20,30])
        with tempfile.TemporaryDirectory(dir=self.scratch) as folder:
            disposable = Path(folder)
            project = disposable / 'synthetic.cutstudio.json'
            registry = disposable / 'effect-packages-v1.json'
            project.write_text(json.dumps({'test':'unchanged project'}))
            registry.write_text(json.dumps({'test':'unchanged catalog'}))
            before = {f.name:f.read_bytes() for f in disposable.iterdir()}
            candidate = self.worker._run(1,1,original,reject=True)
            self.assertEqual(candidate.returncode,70)
            self.assertEqual(candidate.stdout,expected)
            self.assertFalse(candidate.stderr)
            adopted = original
            try:
                adopted = self.worker.apply(width=1,height=1,rgb8=original,reject=True)
            except WorkerFailed as error:
                self.assertEqual(str(error),'worker output not committed')
            else:
                self.fail('nonzero worker was accepted')
            self.assertEqual(adopted,original)
            self.assertEqual({f.name:f.read_bytes() for f in disposable.iterdir()},before)
            self.assertEqual(self.worker.apply(width=1,height=1,rgb8=original),expected)

    def test_exact_byte_contract_checked_at_both_boundary_ends(self):
        with patch.object(self.worker,'_run') as launch:
            for width,height,frame in [(65,1,b'abc'),(True,1,b'abc'),(1,1,b'a'),(1,1,b'abcd')]:
                with self.assertRaisesRegex(WorkerFailed,'invalid rgb8 size'):
                    self.worker.apply(width=width,height=height,rgb8=frame)
            launch.assert_not_called()
        for width,height,frame in [(1,1,b'a'),(1,1,b'abcd'),(65,1,b'abc')]:
            result = self.worker._run(width,height,frame)
            self.assertEqual(result.returncode,64)
            self.assertFalse(result.stdout)

    def test_no_success_adoption_on_timeout_or_short_success(self):
        with patch.object(self.worker,'_run',side_effect=subprocess.TimeoutExpired('fixed unit test',2)):
            with self.assertRaisesRegex(WorkerFailed,'did not complete'):
                self.worker.apply(width=1,height=1,rgb8=b'abc')
        with patch.object(self.worker,'_run',return_value=subprocess.CompletedProcess([],0,b'ab',b'')):
            with self.assertRaisesRegex(WorkerFailed,'not committed'):
                self.worker.apply(width=1,height=1,rgb8=b'abc')


if __name__ == '__main__':
    unittest.main()
