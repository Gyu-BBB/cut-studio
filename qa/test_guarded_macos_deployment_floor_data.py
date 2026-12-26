"""Pure in-memory witness shape/independent expected oracle, no main or audit."""
import unittest
from pathlib import Path
from qa import guarded_macos_deployment_floor_data as witness
from qa import offline_macos_deployment_floor as product


class FixedFloorWitness(unittest.TestCase):
    def test_fixed_oracle_and_no_runtime_claim(self):
        self.assertEqual(witness.ROOT,Path("/private/tmp/cut-hidden-ffmpeg-integrated-195"))
        proof=witness.observe(product)
        self.assertEqual(proof,witness.EXPECTED)
        self.assertEqual(proof['maximumFloor'],'13.3.1')
        self.assertEqual(proof['destinationCases'],5)
        self.assertEqual(proof['malformedDeclarationsRefused'],16)
        self.assertEqual(proof['bindingRefusals'],7)
        self.assertFalse(proof['actualObservationCollected'])

    def test_fixture_is_in_memory_and_has_non_entry_floor(self):
        m,o=witness.fixture()
        self.assertEqual(set(o['observations']),{'bin/python','bin/ffmpeg','bin/ffprobe','lib/codec.dylib'})
        self.assertNotIn('lib/codec.dylib',{e['path'] for e in m['entries'].values()})
        self.assertIn('minos 13.3.1',o['observations']['lib/codec.dylib']['arm64LoadCommands'])

    def test_descriptor_source_read_and_directory_swap_refusals(self):
        import io
        import os
        from pathlib import Path
        import stat
        from types import SimpleNamespace
        from unittest.mock import patch
        raw=b'fixed synthetic source bytes'
        uid=501
        def meta(ino,mode,owner=uid,size=0):
            return SimpleNamespace(st_dev=1,st_ino=ino,st_mode=mode,st_nlink=1,st_uid=owner,
                                   st_size=size,st_mtime_ns=1,st_ctime_ns=1)
        base=meta(1,stat.S_IFDIR|0o1777,owner=0)
        root=meta(2,stat.S_IFDIR|0o700);qa=meta(3,stat.S_IFDIR|0o700)
        source=meta(4,stat.S_IFREG|0o600,size=len(raw))
        swapped=meta(5,stat.S_IFDIR|0o700)
        flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
        class Stream(io.BytesIO):
            def fileno(self):return 13
        for case in ('valid','rootSwap','qaSwap','qaSymlink','fileSwap'):
            paths={Path('/private/tmp'):base,witness.ROOT:root,witness.ROOT/'qa':qa}
            def lstat(path):
                if case=='rootSwap' and path==witness.ROOT:return swapped
                if case=='qaSwap' and path==witness.ROOT/'qa':return swapped
                return paths[path]
            def relative(name,*,dir_fd,follow_symlinks):
                self.assertFalse(follow_symlinks)
                if dir_fd==10 and name==witness.ROOT.name:return root
                if dir_fd==11 and name=='qa':
                    return meta(3,stat.S_IFLNK|0o777) if case=='qaSymlink' else qa
                self.assertEqual((dir_fd,name),(12,'offline_macos_deployment_floor.py'))
                return source
            def fstat(fd):
                return {10:base,11:root,12:qa,13:meta(6,stat.S_IFREG|0o600,size=len(raw)) if case=='fileSwap' else source}[fd]
            with self.subTest(case=case),patch.object(Path,'resolve',lambda self,strict:self),patch.object(Path,'lstat',lstat),patch.object(witness.os,'stat',relative),patch.object(witness.os,'fstat',fstat),patch.object(witness.os,'geteuid',return_value=uid),patch.object(witness.os,'open',side_effect=[10,11,12,13]) as opened,patch.object(witness.os,'fdopen',side_effect=lambda *_:Stream(raw)) as fdopen,patch.object(witness.os,'close') as closed,patch.object(witness,'PIN',witness.sha(raw)):
                if case=='valid':
                    self.assertEqual(witness.source_bytes(),raw)
                    self.assertEqual(opened.call_args_list[0].args,(Path('/private/tmp'),flags))
                    self.assertEqual(opened.call_args_list[1].kwargs,{'dir_fd':10})
                    self.assertEqual(opened.call_args_list[2].kwargs,{'dir_fd':11})
                    self.assertEqual(opened.call_args_list[3].args,('offline_macos_deployment_floor.py',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK))
                    self.assertEqual(opened.call_args_list[3].kwargs,{'dir_fd':12})
                    self.assertEqual([v.args[0] for v in closed.call_args_list],[12,11,10])
                else:
                    with self.assertRaises(ValueError):witness.source_bytes()
                    if case!='fileSwap':fdopen.assert_not_called()
