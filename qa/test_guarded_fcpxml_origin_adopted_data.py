"""Reader and audit mocked tests; never open the sealed actual fixture."""
import copy
import os
from pathlib import Path
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from qa import guarded_fcpxml_origin_adopted_data as g


class FixedReader(unittest.TestCase):
    def test_manifest_exact_count_and_binding(self):
        body=(g.SOURCE/g.MANIFEST).read_bytes()
        rows=g.source_manifest(body)
        self.assertEqual(len(rows),415)
        self.assertIn(g.XML,rows)
        self.assertEqual(len(set(rows)-g.QA_NAMES),411)
        with self.assertRaises(ValueError):g.source_manifest(body+b' ')
        with self.assertRaises(ValueError):g.source_manifest(b'{}')

    def test_startup_environment_closed(self):
        self.assertEqual(g.startup_environment(g.ENV,501),g.ENV)
        self.assertEqual(g.startup_environment(g.ENV|{g.MAC_CF_ENV:'0x1F5:0x0:0x0'},501),g.ENV)
        for other in ({'HOME':'/tmp/else'},{'PYTHONPATH':'/tmp/else'},
                       {g.MAC_CF_ENV:'0x1F6:0x0:0x0'},{g.MODE:'0'}):
            with self.subTest(key=next(iter(other))),self.assertRaises(ValueError):
                g.startup_environment(g.ENV|other,501)

    def test_historical_and_alias_root_refused_before_any_access(self):
        for root in (Path('/private/tmp/cut-fcpxml-origin-media-fixture'),
                     Path('/private/tmp/cut-fcpxml-origin-media-fixture-diagnostic-184'),
                     Path('/private/tmp/cut-fcpxml-origin-media-fixture-predicate-185'),
                     Path('/tmp/cut-fcpxml-origin-media-fixture-explicit-vui-185'),g.ROOT/'nested'):
            with patch.object(Path,'resolve',side_effect=AssertionError('must not resolve')) as resolve:
                with self.assertRaises(ValueError):g.read_fixture(root)
                resolve.assert_not_called()

    def test_exact_inventory_and_postcheck_without_real_reads(self):
        # All filesystem operations are mocked, including successful root.
        root_stat=SimpleNamespace(st_dev=1,st_ino=2,st_uid=os.geteuid(),st_mode=stat.S_IFDIR|0o700,
                                  st_nlink=1,st_size=1,st_mtime_ns=1,st_ctime_ns=1)
        leaf_stat=SimpleNamespace(st_dev=1,st_ino=3,st_uid=os.geteuid(),st_mode=stat.S_IFREG|0o600,
                                  st_nlink=1,st_size=1,st_mtime_ns=1,st_ctime_ns=1)
        def lstat(p):return root_stat if p==g.ROOT else leaf_stat
        def read(p,cap,private):
            self.assertEqual(p.parent,g.ROOT);self.assertTrue(private)
            self.assertEqual(cap,g.FILES[p.name][0]);return p.name.encode(),g.stamp(leaf_stat)
        def digest(body):return g.FILES[body.decode()][1]
        with patch.object(Path,'resolve',lambda p,strict=False:p),patch.object(Path,'lstat',lstat),             patch.object(g.os,'listdir',return_value=list(g.FILES)),patch.object(g,'read_bound',side_effect=read),             patch.object(g,'sha',side_effect=digest):
            bodies,identity=g.read_fixture(g.ROOT)
            self.assertEqual(set(bodies),set(g.FILES))
            self.assertEqual(identity[0],g.stamp(root_stat))
        with patch.object(Path,'resolve',lambda p,strict=False:p),patch.object(Path,'lstat',lstat),             patch.object(g.os,'listdir',return_value=[*g.FILES,'foreign']),             patch.object(g,'read_bound',side_effect=AssertionError('must not read')):
            with self.assertRaises(ValueError):g.read_fixture(g.ROOT)

    def test_audit_denies_every_write_network_and_unknown_reads(self):
        src=Path('/private/tmp/synthetic-src');root=Path('/private/tmp/synthetic-fixture')
        p=g.AuditBoundary(src,g.PREFIX,root,{src/'server.py'})
        with patch.object(Path,'resolve',lambda p,strict=False:p):
            for path in (root/'sources.json',root/'Origin Sound.wav',src/'server.py',g.PREFIX/'lib/python3.13/json/__init__.py'):
                p.audit('open',(str(path),'r',os.O_RDONLY))
            for event,args in (
                 ('open',(str(root/'sources.json'),'w',os.O_WRONLY)),
                 ('open',(str(root/'foreign'),'r',os.O_RDONLY)),
                 ('open',(str(src/'unapproved.py'),'r',os.O_RDONLY)),
                 ('open',(str(g.PREFIX/'lib/python3.13/site-packages/foreign.py'),'r',os.O_RDONLY)),
                 ('open',(3,'r',os.O_RDONLY)),('os.mkdir',(str(root/'new'),0o700,-1)),
                 ('os.rename',()),('socket.connect',()),('subprocess.Popen',()),('os.posix_spawn',()),
                 ('os.listdir',(str(root/'nested'),))):
                with self.subTest(event=event),self.assertRaises(RuntimeError):p.audit(event,args)
        self.assertEqual(len(p.denied),11)


if __name__=='__main__':unittest.main()
