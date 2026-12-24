"""Real tiny local file/directory tests, no actual media or subprocess."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from qa import long_chunk_plan as q
from qa import long_chunk_store as s
from qa.test_long_chunk_plan import make_plan,record


class DurableStore(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent=Path(self.temp.name);self.parent.chmod(0o700)
        self.root=self.parent/s.ROOT;self.p=make_plan()
        self.anchor=q.digest(q.encode(self.p,q.initial(self.p)))
        self.part=b'synthetic-part'
        self.r=record(self.p,0,self.part)

    def create(self):
        return s.Store(self.parent,self.p,self.anchor,create=True)

    def reopen(self,anchor=None):
        return s.Store(self.parent,self.p,self.anchor if anchor is None else anchor)

    def stage(self,name,body):
        target=self.root/name
        target.write_bytes(body);target.chmod(0o600)

    def test_create_append_reopen_and_serial_lease(self):
        with self.create() as store:
            self.assertEqual(store.snapshot(),(q.initial(self.p),frozenset()))
            self.assertEqual(self.root.stat().st_mode&0o777,0o700)
            self.assertEqual((self.root/s.STATE).stat().st_mode&0o777,0o600)
            with self.assertRaisesRegex(ValueError,'QA03_STORE_BUSY'):
                self.reopen()
            next_sha=store.prospective(self.r,self.part)
            with self.assertRaisesRegex(ValueError,'QA03_NEXT_STATE_CHANGED'):
                store.commit(self.r,self.part,'f'*64)
            self.assertEqual(set(x.name for x in self.root.iterdir()),{s.STATE})
            self.assertEqual(store.commit(self.r,self.part,next_sha),next_sha)
            self.assertEqual(list(store.iter_committed()),[(0,self.part)])
        with self.assertRaisesRegex(ValueError,'QA03_STATE_CHANGED'):self.reopen()
        with self.reopen(next_sha) as store:
            old=store.snapshot()[0];self.assertEqual(len(old.records),1)
            r=record(self.p,1,b'next');n=store.prospective(r,b'next')
            self.assertEqual(store.commit(r,b'next',n),n)
            self.assertEqual(list(store.iter_committed()),[(0,self.part),(1,b'next')])
            self.assertEqual((self.root/'part001.mp4').stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):self.create()

    def test_independent_process_lease_and_pin(self):
        # Separate interpreter and descriptor, no media/server or data reads.
        script="""import fcntl,os,sys
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
try:
    try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:sys.exit(75)
finally:os.close(fd)
"""
        with self.create():
            result=subprocess.run([sys.executable,'-B','-c',script,str(self.root)],
                                  timeout=5,capture_output=True,check=False)
            self.assertEqual(result.returncode,75)
        result=subprocess.run([sys.executable,'-B','-c',script,str(self.root)],
                              timeout=5,capture_output=True,check=False)
        self.assertEqual(result.returncode,0)

    def test_strict_store_and_part_tamper(self):
        with self.create() as store:
            new=store.prospective(self.r,self.part)
            store.commit(self.r,self.part,new)
        self.stage('unexpected',b'untouched')
        with self.assertRaisesRegex(ValueError,'QA03_STORE_FILE_SET_CHANGED'):self.reopen(new)
        self.assertEqual((self.root/'unexpected').read_bytes(),b'untouched')
        (self.root/'unexpected').unlink()
        self.stage('part000.mp4',b'tampered')
        with self.assertRaisesRegex(ValueError,'QA03_CHUNK_CHANGED'):self.reopen(new)
        self.assertEqual((self.root/'part000.mp4').read_bytes(),b'tampered')

    def test_stage_tamper_refused_before_any_recovery_mutation(self):
        with self.create() as store:
            next_sha=store.prospective(self.r,self.part)
        self.stage(s.STAGED_PART,b'not-the-part')
        with self.reopen() as store:
            ledger,pending=store.snapshot()
            self.assertEqual(pending,{s.STAGED_PART})
            with self.assertRaisesRegex(ValueError,'QA03_STORE_RECOVERY_REQUIRED'):
                store.commit(self.r,self.part,next_sha)
            with self.assertRaisesRegex(ValueError,'QA03_CHUNK_CHANGED'):
                store.commit(self.r,self.part,next_sha,recover=True)
            self.assertEqual(store.snapshot()[0],ledger)
            self.assertEqual((self.root/s.STAGED_PART).read_bytes(),b'not-the-part')
        (self.root/s.STAGED_PART).unlink()
        # Exact partial write has the expected content prefix.
        self.stage(s.STAGED_PART,self.part[:3])
        with self.reopen() as store:
            self.assertEqual(store.commit(self.r,self.part,next_sha,recover=True),next_sha)

    def test_crash_after_link_before_unlink(self):
        with self.create() as store:
            next_sha=store.prospective(self.r,self.part)
            with patch.object(s.os,'unlink',side_effect=OSError('synthetic stop')):
                with self.assertRaises(OSError):store.commit(self.r,self.part,next_sha)
            self.assertEqual((self.root/s.STAGED_PART).stat().st_nlink,2)
            self.assertEqual(store.snapshot()[1],{s.STAGED_PART,'part000.mp4'})
        with self.reopen() as store:
            store.commit(self.r,self.part,next_sha,recover=True)
            self.assertEqual((self.root/'part000.mp4').stat().st_nlink,1)
            self.assertFalse((self.root/s.STAGED_PART).exists())

    def test_crash_before_manifest_replace_then_explicit_resume(self):
        with self.create() as store:
            next_sha=store.prospective(self.r,self.part)
            with patch.object(s.os,'replace',side_effect=OSError('synthetic stop')):
                with self.assertRaises(OSError):store.commit(self.r,self.part,next_sha)
            self.assertEqual(store.snapshot()[1],{s.STAGED_STATE,'part000.mp4'})
        with self.reopen() as store:
            with self.assertRaisesRegex(ValueError,'QA03_STORE_RECOVERY_REQUIRED'):
                store.commit(self.r,self.part,next_sha)
            with self.assertRaisesRegex(ValueError,'QA03_NEXT_STATE_CHANGED'):
                store.commit(self.r,self.part,'a'*64,recover=True)
            self.assertEqual(store.commit(self.r,self.part,next_sha,recover=True),next_sha)
        with self.reopen(next_sha) as store:
            self.assertEqual(list(store.iter_committed()),[(0,self.part)])

    def test_partial_manifest_recovery_refuses_tamper(self):
        with self.create() as store:
            next_sha=store.prospective(self.r,self.part)
            with patch.object(s.os,'replace',side_effect=OSError('synthetic stop')):
                with self.assertRaises(OSError):store.commit(self.r,self.part,next_sha)
        good=(self.root/s.STAGED_STATE).read_bytes()
        self.stage(s.STAGED_STATE,b'wrong-prefix')
        with self.reopen() as store:
            with self.assertRaisesRegex(ValueError,'QA03_STATE_CHANGED'):
                store.commit(self.r,self.part,next_sha,recover=True)
            self.assertEqual((self.root/'part000.mp4').read_bytes(),self.part)
            self.assertEqual((self.root/s.STAGED_STATE).read_bytes(),b'wrong-prefix')
        self.stage(s.STAGED_STATE,good[:13])
        with self.reopen() as store:
            self.assertEqual(store.commit(self.r,self.part,next_sha,recover=True),next_sha)

    def test_crash_after_manifest_replace_reopen_pinned_new_state_only(self):
        replace_real=s.os.replace
        def interrupted(*args,**kwargs):
            replace_real(*args,**kwargs)
            raise OSError('synthetic stop after replace')
        with self.create() as store:
            next_sha=store.prospective(self.r,self.part)
            with patch.object(s.os,'replace',side_effect=interrupted):
                with self.assertRaises(OSError):store.commit(self.r,self.part,next_sha)
        with self.assertRaisesRegex(ValueError,'QA03_STATE_CHANGED'):self.reopen()
        with self.reopen(next_sha) as store:self.assertEqual(list(store.iter_committed()),[(0,self.part)])

    def test_symlink_hardlink_mode_and_root_identity_refusal(self):
        with self.create():pass
        outside=self.parent/'outside';outside.write_bytes(b'keep')
        (self.root/s.STAGED_PART).symlink_to(outside)
        with self.assertRaises(ValueError):self.reopen()
        self.assertEqual(outside.read_bytes(),b'keep')
        (self.root/s.STAGED_PART).unlink()
        outside.chmod(0o600);os.link(outside,self.root/s.STAGED_PART)
        with self.assertRaises(ValueError):self.reopen()
        (self.root/s.STAGED_PART).unlink()
        self.stage(s.STAGED_PART,b'prefix')
        (self.root/s.STAGED_PART).chmod(0o644)
        with self.assertRaises(ValueError):self.reopen()
        (self.root/s.STAGED_PART).unlink()
        with self.reopen() as store:
            self.root.rename(self.parent/'moved')
            self.root.mkdir(mode=0o700)
            with self.assertRaisesRegex(ValueError,'QA03_STORE_DIRECTORY_CHANGED'):store.snapshot()

    def test_exact_plan_order_and_certification_body_enforced(self):
        with self.create() as store:
            for rec,body in ((record(self.p,1,self.part),self.part),
                            (self.r,b'not-part'),
                            (replace(self.r,binding='a'*64),self.part)):
                with self.assertRaises(ValueError):store.prospective(rec,body)
            self.assertEqual(store.snapshot()[1],set())
            self.assertEqual(set(x.name for x in self.root.iterdir()),{s.STATE})


if __name__=='__main__':unittest.main()
