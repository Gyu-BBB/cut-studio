"""Synthetic source slots only; no real app extraction or runtime invocation."""
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

import offline_source_package as source
import offline_source_slots as slots


class SourceSlots(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base/'private-slots'
        self.root.mkdir(mode=0o700)

    def archive(self, name, revision='a'*40, version=b'0.1.0\n', format_id=source.FORMAT):
        files = {n:b'inert synthetic fixture' for n in source.required_sources(format_id,{})}
        files[source.LAUNCHER] = b'# inert fixture '+source.GUARD+b'\n'
        files['VERSION'] = version
        files['static/index.html'] = b'<script src="fixture.js"></script>'
        files['static/fixture.js'] = b'// inert synthetic'
        manifest = {'format':format_id,'revision':revision,
                    'files':{n:source.sha(b) for n,b in files.items()}}
        files[source.MANIFEST] = json.dumps(manifest,ensure_ascii=False).encode()
        path = self.base/name
        with zipfile.ZipFile(path,'w') as z:
            for n,b in files.items():
                zi = zipfile.ZipInfo(n)
                zi.create_system = 3
                zi.external_attr = (stat.S_IFREG | 0o644) << 16
                z.writestr(zi,b)
        path.chmod(0o600)
        return path,slots.digest(path.read_bytes()),files

    def test_install_two_exact_versions_and_select_previous_without_change(self):
        a,ah,af = self.archive('a.zip')
        b,bh,bf = self.archive('b.zip','b'*40,b'0.2.0\n')
        r1 = slots.prepare(self.root,a,ah,approved=True)
        r2 = slots.prepare(self.root,b,bh,approved=True)
        self.assertEqual((r1['version'],r2['version']),('0.1.0','0.2.0'))
        self.assertEqual(slots.verify(self.root,ah),r1)
        self.assertEqual(slots.verify(self.root,bh),r2)
        for pin,files,original in ((ah,af,a),(bh,bf,b)):
            p=self.root/('source-'+pin)
            self.assertEqual((p/slots.ARCHIVE).read_bytes(),original.read_bytes())
            self.assertEqual(set(x.relative_to(p/'app').as_posix() for x in (p/'app').rglob('*') if x.is_file()),set(files))
            for n,v in files.items():
                f=p/'app'/n
                self.assertEqual(f.read_bytes(),v)
                self.assertEqual(stat.S_IMODE(f.stat().st_mode),0o700 if n==source.LAUNCHER else 0o600)
            self.assertFalse((p/'app'/'data').exists())
            self.assertFalse((p/'runtime').exists())
        self.assertEqual(set(p.name for p in self.root.iterdir()),{'source-'+ah,'source-'+bh})
        for r in (r1,r2):
            self.assertTrue(r['sourceOnly'])
            for k in ('runtimeBundled','runtimeExecuted','cleanMacVerified','redistributionRightsVerified','activeAppChanged'):
                self.assertIs(r[k],False)
        with self.assertRaises(FileExistsError):slots.prepare(self.root,a,ah,approved=True)
        self.assertEqual(slots.verify(self.root,ah),r1)

    def test_no_destination_for_wrong_approval_digest_or_archive(self):
        a,ah,_=self.archive('a.zip')
        for approval,pin in ((False,ah),(True,'0'*64),(True,'../bad')):
            with self.assertRaises(ValueError):slots.prepare(self.root,a,pin,approved=approval)
        legacy,lh,_=self.archive('legacy.zip',format_id=source.LEGACY_FORMAT)
        with self.assertRaises(ValueError):slots.prepare(self.root,legacy,lh,approved=True)
        bad,bh,_=self.archive('bad.zip',version=b'not-version')
        with self.assertRaises(ValueError):slots.prepare(self.root,bad,bh,approved=True)
        a.chmod(0o644)
        with self.assertRaises(ValueError):slots.prepare(self.root,a,ah,approved=True)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_partial_slot_inert_no_ready_and_old_slot_intact(self):
        a,ah,_=self.archive('a.zip')
        old=slots.prepare(self.root,a,ah,approved=True)
        b,bh,_=self.archive('b.zip','b'*40,b'0.2.0')
        with patch.object(slots,'write_app',side_effect=OSError('synthetic write failure')):
            with self.assertRaises(OSError):slots.prepare(self.root,b,bh,approved=True)
        partial=self.root/('source-'+bh)
        self.assertTrue(partial.is_dir())
        self.assertFalse((partial/slots.READY).exists())
        with self.assertRaises((ValueError,OSError)):slots.verify(self.root,bh)
        self.assertEqual(slots.verify(self.root,ah),old)
        with self.assertRaises(FileExistsError):slots.prepare(self.root,b,bh,approved=True)

    def test_recheck_rejects_tampered_file_receipt_permissions_and_extra(self):
        a,ah,_=self.archive('a.zip')
        receipt=slots.prepare(self.root,a,ah,approved=True)
        p=self.root/('source-'+ah)
        f=p/'app'/'VERSION'
        original=f.read_bytes()
        for bad,restore in (
            (lambda: f.write_bytes(b'0.9.0'),lambda: f.write_bytes(original)),
            (lambda: f.chmod(0o644),lambda: f.chmod(0o600)),
            (lambda: (p/'app'/'unexpected').write_bytes(b'bad'),lambda: (p/'app'/'unexpected').unlink()),
            (lambda: (p/slots.READY).write_bytes(b'{}'),lambda: (p/slots.READY).write_bytes(slots.receipt_bytes(receipt))),
            (lambda: (p/'app'/'static'/'link').symlink_to(f),lambda: (p/'app'/'static'/'link').unlink()),
        ):
            bad()
            with self.assertRaises((ValueError,OSError)):slots.verify(self.root,ah)
            restore()
            self.assertEqual(slots.verify(self.root,ah),receipt)
        archive=p/slots.ARCHIVE; raw=archive.read_bytes();archive.write_bytes(raw+b'tampered')
        with self.assertRaises(ValueError):slots.verify(self.root,ah)
        archive.write_bytes(raw)
        self.assertEqual(slots.verify(self.root,ah),receipt)

    def test_nonblocking_and_no_follow_before_any_read(self):
        a,_,_=self.archive('a.zip')
        s=a.stat()
        fields={k:getattr(s,k) for k in ('st_dev','st_ino','st_uid','st_gid','st_mode','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}
        for replacement in (dict(fields,st_mode=stat.S_IFIFO|0o600),dict(fields,st_ino=s.st_ino+1)):
            f=Mock();f.__enter__=Mock(return_value=f);f.__exit__=Mock(return_value=False);f.fileno.return_value=123
            with patch.object(slots,'entry',return_value=s),patch.object(slots.os,'open',return_value=123) as opened,patch.object(slots.os,'fdopen',return_value=f),patch.object(slots.os,'fstat',return_value=SimpleNamespace(**replacement)):
                with self.assertRaises(ValueError):slots.read_leaf(99,'fixture.zip',source.MAX_TOTAL)
                self.assertTrue(opened.call_args.args[1]&os.O_NONBLOCK)
                self.assertTrue(opened.call_args.args[1]&os.O_NOFOLLOW)
                f.read.assert_not_called()

    def test_root_symlink_or_nonprivate_refused(self):
        a,ah,_=self.archive('a.zip')
        alias=self.base/'alias';alias.symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(ValueError):slots.prepare(alias,a,ah,approved=True)
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):slots.prepare(self.root,a,ah,approved=True)
        self.root.chmod(0o700)
        self.assertEqual(list(self.root.iterdir()),[])

if __name__ == '__main__':
    unittest.main()
