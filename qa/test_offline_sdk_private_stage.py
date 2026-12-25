"""Pure synthetic SDK metadata staging; no installed package copy or code load."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import offline_sdk_dependency_plan as p
import offline_sdk_private_stage as s
from qa.test_offline_sdk_dependency_plan import write_fixture


class PrivateSDKStageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.source=self.root/'installed';meta,_=write_fixture(self.source)
        self.parent=self.root/'outputs';self.parent.mkdir(mode=0o700)
        self.dest=self.parent/'new-sdk'
        for name,val in [('FROZEN',{'mcp':('2.4.0',p.sha(meta))}),('EDGES',{}),('NATIVE_PATHS',frozenset())]:
            self.enterContext(patch.object(p,name,val))
        self.enterContext(patch.object(p,'positive_closure',return_value={'mcp'}))
        self.raw=p.canonical_json(p.build(self.source));self.pin=p.sha(self.raw)
        self.enterContext(patch.object(s,'EXPECTED_PLAN_SHA',self.pin))
        # Synthetic fixture tests never exercise real staging entrypoint.
        self.enterContext(patch('offline_sdk_startup.require'))

    def publish_fixture(self,fd,old,new):
        # Synthetic-only simulation of the production RENAME_EXCL call;
        # no libc loading and no real SDK staging.
        self.assertFalse((self.parent/new).exists())
        os.rename(old,new,src_dir_fd=fd,dst_dir_fd=fd)

    def test_atomic_synthetic_copy_and_exact_receipt(self):
        old=p.tree(self.source)
        with patch.object(s,'rename_exclusive',side_effect=self.publish_fixture) as publish:
            result=s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            publish.assert_called_once()
        self.assertEqual(result['status'],'private_sdk_copy_static_verified')
        self.assertTrue(result['exclusiveAtomicPublication']);self.assertTrue(result['sourceUnchanged'])
        self.assertEqual(p.tree(self.source),old)
        self.assertEqual({x.name for x in self.parent.iterdir()},{self.dest.name})
        self.assertEqual(s.validate_output(self.dest,self.raw,self.pin)['fileCount'],5)
        for key in p.FALSE_FLAGS:self.assertIs(result[key],False)
        # A receipt cannot bless mutated private bytes.
        (self.dest/s.PACKAGES/'mcp/__init__.py').write_bytes(b'changed')
        with self.assertRaises(ValueError):s.validate_output(self.dest,self.raw,self.pin)

    def test_wrong_approval_manifest_and_existing_destination_no_write(self):
        with patch.object(s,'rename_exclusive') as publish:
            for raw,pin,approve in ((self.raw,self.pin,False),(self.raw,'0'*64,True),(self.raw+b' ',self.pin,True)):
                with self.assertRaises(ValueError):s.stage(self.source,raw,pin,self.dest,approve=approve)
            self.assertEqual(list(self.parent.iterdir()),[])
            self.dest.mkdir(mode=0o700);sentinel=self.dest/'unrelated';sentinel.write_bytes(b'preserve')
            with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            self.assertEqual(sentinel.read_bytes(),b'preserve')
            publish.assert_not_called()

    def test_exclusive_publication_failure_never_retries_or_overwrites(self):
        with patch.object(s,'rename_exclusive',side_effect=FileExistsError('synthetic conflict')) as publish:
            with self.assertRaises(FileExistsError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            publish.assert_called_once()
        self.assertEqual(list(self.parent.iterdir()),[])

    def test_original_change_during_copy_refused_before_publication(self):
        real=s.write_at;changed=False
        def change(fd,name,data):
            nonlocal changed
            real(fd,name,data)
            if not changed:
                changed=True
                (self.source/'mcp/__init__.py').write_bytes(b'owned synthetic mutation')
        with patch.object(s,'write_at',side_effect=change),patch.object(s,'rename_exclusive') as publish:
            with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            publish.assert_not_called()
        self.assertEqual(list(self.parent.iterdir()),[])

    def test_private_parent_symlink_and_nonprivate_mode_refused(self):
        wrong=self.root/'wrong';wrong.mkdir(mode=0o755)
        link=self.root/'alias';link.symlink_to(self.parent)
        with patch.object(s,'rename_exclusive') as publish:
            for where in (wrong/'new-sdk',link/'new-sdk',self.source/'new-sdk'):
                with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,where,approve=True)
            publish.assert_not_called()


if __name__=='__main__':unittest.main()
