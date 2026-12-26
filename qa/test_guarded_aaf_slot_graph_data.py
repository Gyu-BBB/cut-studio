"""Pure guard source/metadata checks; never launch graph witness or AAF worker."""
import hashlib
import inspect
import os
from pathlib import Path
import unittest

from qa import guarded_aaf_slot_graph_data as guard
from qa import guarded_otio_origin_adopted_data as prior

ROOT=Path(__file__).resolve().parents[1]


class FixedSlotGraphGuard(unittest.TestCase):
    def test_exact_source_contract(self):
        self.assertEqual(guard.FIXED_ROOT,Path('/private/tmp/cut-hidden-ffmpeg-integrated-195'))
        self.assertEqual(guard.PREFIX,prior.PREFIX)
        self.assertEqual(set(guard.PINS),{'aaf_inspect.py','aaf_stereo.py','aaf_export.py',
            'aaf_relink.py','aaf_gain.py','qa/test_aaf_slot_state_loss.py','qa/test_aaf_paired_descriptor_loss.py'})
        self.assertEqual({k for _,k in guard.MODULES},set(guard.PINS))
        for name,pin in guard.PINS.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),pin)
        self.assertEqual(len(guard.MODULES),7)

    def test_startup_and_bounded_reader_parity(self):
        for name in ('need','sha','stamp','startup_environment','read_bound'):
            self.assertEqual(inspect.getsource(getattr(guard,name)),inspect.getsource(getattr(prior,name)))
        before=inspect.getsource(prior.boundary)
        old="SOURCE==Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')"
        self.assertEqual(before.count(old),1)
        self.assertEqual(before.replace(old,'SOURCE==FIXED_ROOT',1),inspect.getsource(guard.boundary))
        self.assertEqual(guard.startup_environment(guard.ENV,1),guard.ENV)
        with self.assertRaises(ValueError):
            guard.startup_environment({**guard.ENV,'PYTHONPATH':'/invalid'},1)

    def test_narrower_read_policy_and_process_denial(self):
        allowed=guard.FIXED_ROOT/'aaf_inspect.py'
        policy=guard.AuditBoundary(guard.FIXED_ROOT,guard.PREFIX,{allowed})
        self.assertTrue(policy.readable(allowed))
        self.assertFalse(policy.readable(guard.FIXED_ROOT/'not-pinned.py'))
        self.assertFalse(policy.readable(guard.FIXED_ROOT/'__pycache__'/'aaf_inspect.cpython-313.pyc'))
        self.assertFalse(policy.readable(guard.PREFIX/'lib/python3.13/site-packages/aaf2/__init__.py'))
        self.assertTrue(policy.readable(guard.PREFIX/'lib/python3.13/unittest/mock.py'))
        self.assertEqual(policy.PROCESS,prior.AuditBoundary.PROCESS)
        self.assertEqual(policy.DENY,prior.AuditBoundary.DENY)
        for event,args in (('subprocess.Popen',()),('socket.connect',()),('os.mkdir',()),
                           ('import',('aaf2',)),('import',('aaf2.components',)),
                           ('open',(str(allowed),'w',os.O_WRONLY))):
            with self.subTest(event=event),self.assertRaises(RuntimeError):
                policy.audit(event,args)
        self.assertEqual(len(policy.denied),6)
        with self.assertRaises(ValueError):
            guard.pinned_bodies(Path('/not-the-fixed-root'))

if __name__=='__main__':unittest.main()
