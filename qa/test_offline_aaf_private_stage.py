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

    def test_post_publication_failure_retains_unverified_destination(self):
        original=s.validate_output
        def verify(path,*args):
            if path==self.dest:raise ValueError('synthetic final verification failure')
            return original(path,*args)
        with patch.object(s.private,'rename_exclusive',side_effect=self.publication),patch.object(s,'validate_output',side_effect=verify):
            with self.assertRaises(s.PublicationUnverified):
                s.stage(self.source,self.raw,self.pin,self.dest,approve=True)
        self.assertTrue(self.dest.is_dir())
        self.assertEqual({p.name for p in self.parent.iterdir()},{self.dest.name})

    def test_fd_read_never_waits_on_fifo_and_rejects_symlink(self):
        fifo=self.root/'fifo';os.mkfifo(fifo)
        link=self.root/'alias';link.symlink_to(self.payload)
        for path in (fifo,link):
            with self.assertRaises(ValueError):s.static.read(path)

    def test_manifest_read_requires_mode_on_opened_descriptor(self):
        manifest=self.root/'manifest';manifest.write_bytes(b'inert')
        manifest.chmod(0o600)
        self.assertEqual(s.static.read(manifest,exact_mode=0o600),b'inert')
        manifest.chmod(0o644)
        with self.assertRaises(ValueError):s.static.read(manifest,exact_mode=0o600)
        # Simulate replacing the observed path by an owner-readable 0644
        # inode right before its descriptor is acquired.
        manifest.chmod(0o600)
        other=self.root/'replacement';other.write_bytes(b'inert');other.chmod(0o644)
        original=os.open
        def swapped(path,flags,*args,**kwargs):
            if path==manifest.name and flags==s.static.READ_FLAGS:
                os.replace(other,manifest)
            return original(path,flags,*args,**kwargs)
        with patch.object(s.static.os,'open',side_effect=swapped):
            with self.assertRaises(ValueError):s.static.read(manifest,exact_mode=0o600)

    def test_directory_replacement_refused_before_descending(self):
        root=self.source/'aaf2';cache=root/'__pycache__'
        unrelated=self.root/'unrelated';unrelated.mkdir()
        evidence=unrelated/'marker';evidence.write_bytes(b'owned witness')
        original=os.open;mutated=False
        def replaced(path,flags,*args,**kwargs):
            nonlocal mutated
            if path==cache.name and flags==s.static.DIR_FLAGS and not mutated:
                mutated=True
                cache.rename(root/'old-cache');cache.symlink_to(unrelated)
            return original(path,flags,*args,**kwargs)
        # A replacement after no-follow stat cannot cause enumeration of
        # the unrelated tree because child open itself denies links.
        with patch.object(s.static.os,'open',side_effect=replaced):
            with self.assertRaises((ValueError,OSError)):s.static.tree(root)
        self.assertTrue(mutated);self.assertEqual(evidence.read_bytes(),b'owned witness')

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


class StaticClosure(unittest.TestCase):
    def test_complete_closure_before_any_module_exec_and_no_path_injection(self):
        from qa import offline_aaf_isolated_launcher as cli
        import hashlib
        import sys
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve()
            names=('offline_aaf_stage_fs','offline_aaf_private_stage')
            bodies=(b'raise AssertionError("must not execute early")',b'inert alternate body')
            pins={k:hashlib.sha256(v).hexdigest() for k,v in zip(names,bodies)}
            for k,v in zip(names,bodies):(root/(k+'.py')).write_bytes(v)
            original=list(sys.path)
            with patch.object(cli,'PINS',pins):
                # Tamper only second file; first is valid but cannot execute.
                (root/(names[1]+'.py')).write_bytes(b'changed')
                fake_modules={k:v for k,v in sys.modules.items() if k not in names}
                with patch.dict(sys.modules,fake_modules,clear=True):
                    with self.assertRaises(ValueError):cli.load_verified(root)
                self.assertEqual(sys.path,original)
                # First-module symlink and FIFO refused by descriptor policy.
                first=root/(names[0]+'.py');first.unlink();first.symlink_to(root/(names[1]+'.py'))
                with self.assertRaises(OSError):cli.pinned_sources(root)
                first.unlink();os.mkfifo(first)
                with self.assertRaises(ValueError):cli.pinned_sources(root)
    def test_synthetic_pinned_bodies_resolve_without_any_app_path(self):
        from qa import offline_aaf_isolated_launcher as cli
        import hashlib
        import sys
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();a='offline_aaf_stage_fs';b='offline_aaf_private_stage'
            bodies={a:b'proof=17',b:b'import offline_aaf_stage_fs as fs\nproof=fs.proof'}
            for name,body in bodies.items():(root/(name+'.py')).write_bytes(body)
            # Neither alternate package nor cache is searched by verified loader.
            (root/'json.py').write_bytes(b'raise AssertionError("shadow")')
            (root/'__pycache__').mkdir()
            (root/'__pycache__'/(a+'.cpython-313.pyc')).write_bytes(b'untrusted cache')
            pins={k:hashlib.sha256(v).hexdigest() for k,v in bodies.items()}
            old=list(sys.path);fake={k:v for k,v in sys.modules.items() if k not in pins}
            with patch.object(cli,'PINS',pins),patch.dict(sys.modules,fake,clear=True):
                loaded=cli.load_verified(root)
                self.assertEqual(loaded.proof,17)
                self.assertTrue(loaded.__cut_aaf_source_verified__)
                self.assertEqual(sys.path,old)

    def test_real_pins_match_source_only(self):
        from qa import offline_aaf_isolated_launcher as cli
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(set(cli.pinned_sources(root)),set(cli.PINS))


if __name__=='__main__':unittest.main()
