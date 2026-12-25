"""Inert synthetic package only; no actual AAF copy/import or native rename."""
import base64
import csv
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import offline_aaf_private_stage as s


class StaticAafStage(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve();self.source=self.root/'site-packages'
        self.source.mkdir(mode=0o700)
        self.parent=self.root/'private-parent';self.parent.mkdir(mode=0o700)
        self.dest=self.parent/'pyaaf2-static'
        sources={'aaf2/__init__.py':b'inert fixture bytes'}
        metadata={s.DIST+'/'+k:('metadata '+k).encode() for k in s.META_PINS}
        hashed={**sources,**metadata,**{k:b'excluded' for k in s.EXCLUDED}}
        cache='aaf2/__pycache__/__init__.cpython-313.pyc'
        record=io.StringIO(newline='');writer=csv.writer(record)
        for name,data in sorted(hashed.items()):
            digest=base64.urlsafe_b64encode(bytes.fromhex(s.sha(data))).decode().rstrip('=')
            writer.writerow((name,'sha256='+digest,len(data)))
        writer.writerow((cache,'',''));writer.writerow((s.RECORD,'',''))
        body=record.getvalue().encode()
        for name,data in {**hashed,cache:b'inert cache',s.RECORD:body}.items():
            path=self.source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        for k,v in {
            'RECORD_PIN':s.sha(body),'ROOT_PIN':s.sha(str(self.source).encode()),
            'SOURCE_COUNT':1,'CACHE_COUNT':1,'HASHED_BYTES':sum(map(len,hashed.values())),
            'STAGED_BYTES':sum(map(len,(*sources.values(),*metadata.values()))),
            'META_PINS':{Path(n).name:s.sha(b) for n,b in metadata.items()},
        }.items():self.enterContext(patch.object(s,k,v))
        def fake_root(path):
            if path!=self.source:raise ValueError('wrong source')
            return {str(path):s.dir_stamp(path)}
        def fake_output(path):
            if path!=self.dest:raise ValueError('wrong output')
            s.private.private_dir(path.parent)
        self.enterContext(patch.object(s,'source_root',side_effect=fake_root))
        self.enterContext(patch.object(s,'output_parent',side_effect=fake_output))
        self.enterContext(patch.object(s,'startup'))
        self.plan,self.before=s.build(self.source);self.raw=s.canonical(self.plan);self.pin=s.sha(self.raw)
        self.enterContext(patch.object(s,'EXPECTED_PLAN_SHA',self.pin))
        self.payload=self.source/'aaf2/__init__.py'

    def publication(self,fd,old,new):
        self.assertFalse((self.parent/new).exists())
        os.rename(old,new,src_dir_fd=fd,dst_dir_fd=fd)

    def test_exact_inert_stage_and_receipt_tamper(self):
        with patch.object(s.private,'rename_exclusive',side_effect=self.publication) as pub:
            receipt=s.stage(self.source,self.raw,self.pin,self.dest,approve=True);pub.assert_called_once()
        self.assertTrue(receipt['sourceUnchanged']);self.assertEqual(receipt['fileCount'],5)
        self.assertEqual(s.build(self.source),(self.plan,self.before))
        check=s.validate_output(self.dest,self.raw,self.pin)
        self.assertEqual(check['fileCount'],5)
        self.assertFalse(any(check[k] for k in s.FALSE_FLAGS))
        files,_,_=s.static.tree(self.dest/s.PKG,private=True)
        self.assertEqual(set(files),set(self.plan['files']))
        (self.dest/s.PKG/'aaf2/__init__.py').write_bytes(b'changed')
        with self.assertRaises(ValueError):s.validate_output(self.dest,self.raw,self.pin)

    def test_source_hash_inventory_symlink_and_hardlink_refusal(self):
        with patch.object(s.private,'rename_exclusive') as pub:
            for mode in ('extra','directory','symlink','hardlink','changed'):
                with self.subTest(mode=mode):
                    extra=self.source/'aaf2/unexpected'
                    original=self.payload.read_bytes()
                    if mode=='extra':extra.write_bytes(b'inert')
                    elif mode=='directory':extra.mkdir()
                    elif mode=='symlink':extra.symlink_to(self.payload)
                    elif mode=='hardlink':os.link(self.payload,extra)
                    else:self.payload.write_bytes(b'changed')
                    try:
                        with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
                    finally:
                        if mode=='directory':extra.rmdir()
                        elif mode=='changed':self.payload.write_bytes(original)
                        else:extra.unlink()
            pub.assert_not_called();self.assertEqual(list(self.parent.iterdir()),[])

    def test_exact_approval_wrong_root_existing_destination_and_failed_publication(self):
        with patch.object(s.private,'rename_exclusive',side_effect=FileExistsError('synthetic conflict')) as pub:
            for source,raw,pin,dst,approve in (
                (self.source,self.raw,self.pin,self.dest,False),
                (self.source,self.raw+b' ',self.pin,self.dest,True),
                (self.source,self.raw,'0'*64,self.dest,True),
                (self.root,self.raw,self.pin,self.dest,True),
                (self.source,self.raw,self.pin,self.root/'other',True),
            ):
                with self.assertRaises(ValueError):s.stage(source,raw,pin,dst,approve=approve)
            self.assertEqual(list(self.parent.iterdir()),[])
            self.dest.mkdir(mode=0o700);sentinel=self.dest/'prior';sentinel.write_bytes(b'prior')
            with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            self.assertEqual(sentinel.read_bytes(),b'prior');pub.assert_not_called()
            sentinel.unlink();self.dest.rmdir()
            with self.assertRaises(FileExistsError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            pub.assert_called_once();self.assertEqual(list(self.parent.iterdir()),[])

    def test_source_mutation_during_copy_refused_before_publication(self):
        real=s.private.write_at;changed=False
        def mutate(fd,name,data):
            nonlocal changed
            real(fd,name,data)
            if not changed:
                changed=True;self.payload.write_bytes(b'owned synthetic changed')
        with patch.object(s.private,'write_at',side_effect=mutate),patch.object(s.private,'rename_exclusive') as pub:
            with self.assertRaises(ValueError):s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
            pub.assert_not_called();self.assertEqual(list(self.parent.iterdir()),[])


if __name__=='__main__':unittest.main()
