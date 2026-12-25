"""Pure construction tests only. Never calls main/observe or actual Handler."""
import io
import json
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import unittest
import wave

from qa import audio_copy_interchange_data_witness as w

class DataWitness(unittest.TestCase):
    def test_silent_pcm_and_mock_registration(self):
        for bits in (16,24):
            raw=w.silent(bits)
            with wave.open(io.BytesIO(raw),'rb') as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()),(2,bits//8,48000,24000))
                self.assertEqual(f.readframes(24000),bytes(24000*2*(bits//8)))
        for i,key in enumerate(w.SPEC):
            record=w.registration('derived'+str(i),24,key)
            self.assertEqual(record[key]['sourceId'],'source')
            self.assertEqual(record['filename'],record['id']+'.wav')
            self.assertNotIn(key,w.registration('source',16))
            p=w.draft('fixture',['source',record['id']],record['id'])
            self.assertEqual(p['assets'],[{'id':'source'},{'id':record['id']}])
            self.assertEqual(p['clips'][0]['assetId'],record['id'])
        self.assertEqual(w.EXPECTED['missingDerivedRefused'],4)
        self.assertFalse(w.EXPECTED['workerExecuted'])
    def test_audit_no_socket_or_process_and_no_unowned_open(self):
        root=Path('/private/tmp/never-create-audio-witness')
        source=Path('/private/tmp/never-create-source')
        prefix=Path('/private/tmp/never-create-python')
        policy=w.audit_policy(root,source,prefix,{source/'server.py'})
        audit=policy.audit
        audit('open',(str(root/'fixture.wav'),'wb',2))
        audit('open',(str(source/'server.py'),'rb',0))
        for event,args in [('socket.__new__',()),('subprocess.Popen',()),('ctypes.dlopen',()),
                           ('open',('/private/tmp/never-open-external','rb',0)),
                           ('open',(str(source/'unknown.py'),'rb',0)),
                           ('open',(str(source/'server.py'),'wb',2)),
                           ('open',(19,'rb',0)),
                           ('os.listdir',('/private/tmp',)),
                           ('os.scandir',('/private/tmp',)),
                           ('os.rename',(str(root/'a'),'/private/tmp/other',-1,-1)),
                           ('os.rename',(str(root/'a'),str(root/'b'),19,-1)),
                           ('os.remove',('/private/tmp/other',-1)),
                           ('os.mkdir',('/private/tmp/other',0o700,-1)),
                           ('os.rmdir',('/private/tmp/other',-1)),
                           ('os.link',(str(root/'a'),'/private/tmp/other',-1,-1)),
                           ('os.symlink',('/private/tmp/other',str(root/'a'),-1)),
                           ('os.chmod',(str(root/'a'),0o600,-1)),
                           ('os.chown',(str(root/'a'),1,1,-1)),
                           ('os.chdir',(str(root),)),
                           ('os.truncate',(str(root/'a'),0)),
                           ('os.utime',(str(root/'a'),None,None,-1)),
                           ('shutil.copyfile',(str(root/'a'),'/private/tmp/other'))]:
            with self.assertRaisesRegex(RuntimeError,w.ERROR):audit(event,args)
        self.assertEqual(len(policy.denied),22)

    def test_bound_fd_and_allowed_mutations(self):
        root=Path('/private/tmp/never-create-audio-witness')
        source=Path('/private/tmp/never-create-source')
        prefix=Path('/private/tmp/never-create-python')
        policy=w.audit_policy(root,source,prefix,{source/'server.py'})
        a=root/'media/derived.json';b=root/'media/other.json'
        meta=SimpleNamespace(st_dev=1,st_ino=2,st_uid=os.geteuid(),st_mode=stat.S_IFREG|0o600,
                             st_nlink=1,st_size=123,st_mtime_ns=1,st_ctime_ns=2)
        with patch.object(os,'fstat',return_value=meta),patch.object(Path,'lstat',return_value=meta),patch.object(Path,'resolve',side_effect=lambda *a,**k:None):
            # Path canonicalization is exercised independently above; use
            # exact trusted Path return here to isolate descriptor binding.
            with patch.object(policy,'path',side_effect=lambda path,event:Path(path)):
                flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
                self.assertEqual(policy.track_open(lambda *_:19,a,flags),19)
                policy.audit('open',(19,'rb',0))
                with self.assertRaises(RuntimeError):policy.audit('open',(20,'rb',0))
                with self.assertRaises(RuntimeError):policy.audit('open',(19,'wb',os.O_WRONLY))
                with patch.object(os,'fstat',return_value=SimpleNamespace(**(vars(meta)|{'st_ino':3}))):
                    with self.assertRaises(RuntimeError):policy.audit('open',(19,'rb',0))
                with self.assertRaises(RuntimeError):policy.track_open(lambda *_:20,b,flags,dir_fd=99)
                policy.audit('os.rename',(str(a),str(b),-1,-1))
                policy.audit('os.remove',(str(a),-1))
                policy.audit('os.mkdir',(str(root/'media'),0o700,-1))
                policy.audit('os.listdir',(str(root),))
                policy.audit('os.scandir',(str(root),))
                with patch.object(Path,'exists',return_value=False):policy.audit('os.link',(str(a),str(b),-1,-1))

    def test_entire_inventory_contains_held_zip_and_refuses_unexpected(self):
        root=Path('/private/tmp/never-create-audio-witness')
        directories={root,root/'media',root/'projects',root/'exports',root/'recovery'}
        files={root/'ordinary.zip':b'zip',root/'held.wav':b'held',root/'media/source.json':b'{}'}
        def attrs(path):
            directory=path in directories
            return SimpleNamespace(st_dev=1,st_ino=2,st_uid=os.geteuid(),
                                   st_mode=(stat.S_IFDIR|0o700) if directory else (stat.S_IFREG|0o600),
                                   st_nlink=1,st_size=0 if directory else len(files[path]))
        def children(path):return iter(x for x in directories|files.keys() if x!=path and x.parent==path)
        with patch.object(Path,'lstat',attrs),patch.object(Path,'iterdir',children),patch.object(w,'bounded_fixture_bytes',side_effect=lambda path,st:files[path]):
            before=w.inventory(root)
            self.assertEqual(before['held.wav']['sha256'],w.sha(b'held'))
            self.assertEqual(before['ordinary.zip']['sha256'],w.sha(b'zip'))
            self.assertIn('exports',before);self.assertIn('recovery',before)
            files[root/'held.wav']=b'new'
            self.assertNotEqual(before,w.inventory(root))
            files[root/'exports/unexpected.wav']=b'bad'
            with self.assertRaises(ValueError):w.inventory(root)
            del files[root/'exports/unexpected.wav'];files[root/'refused.zip']=b'bad'
            with self.assertRaises(ValueError):w.inventory(root)

    def test_only_os_encoding_hint_removed_from_exact_environment(self):
        hint=w.MAC_CF_ENV;env=dict(w.ENV);uid=501
        self.assertEqual(w.startup_environment(env,uid),env)
        supplied=env|{hint:'0x1f5:0x3:0x0'}
        self.assertEqual(w.startup_environment(supplied,uid),env)
        self.assertIn(hint,supplied)
        for bad in (env|{hint:'0x1f4:0x3:0x0'},env|{hint:'0x1f5:0x3:0x0:0x1'},
                    env|{hint:'0x1f5:0x100000000:0x0'},env|{hint:'anything'},
                    supplied|{'UNRELATED':'x'},supplied|{'PATH':'/tmp'}):
            with self.assertRaises(ValueError):w.startup_environment(bad,uid)

    def test_adapter_refuses_unplanned_route_without_handler(self):
        with self.assertRaises(ValueError):w.call(None,'/api/render',{})
