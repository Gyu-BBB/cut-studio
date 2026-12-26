"""Pure binary framing/receipt projection and mocked descriptor reader tests."""
import json
import struct
import unittest
from unittest.mock import patch
from qa import offline_ffmpeg_deployment_floor as p


def version(a,b,c=0):return a<<16|b<<8|c

def modern(v=version(13,3,1),platform=1):return struct.pack('<IIIIII',0x32,24,platform,v,version(15,0),0)

def legacy(v=version(11,2),cmd=0x24):return struct.pack('<IIII',cmd,16,v,version(12,0))

def macho(commands,kind=2,cpu=p.ARM64,sub=0):
    table=b''.join(commands)
    return struct.pack('<IIIIIIII',0xfeedfacf,cpu,sub,kind,len(commands),len(table),0,0)+table

def floor(raw,kind=2):return p.min_target(lambda o,n:raw[o:o+n],len(raw),kind)


class TargetBytes(unittest.TestCase):
    def test_executable_and_library_target_projection(self):
        # LC_LOAD_DYLINKER/LC_MAIN are opaque frames here, not loader admission.
        self.assertEqual(floor(macho([struct.pack('<III',0xe,32,12)+b'/usr/lib/dyld\0'+bytes(6),modern(),struct.pack('<IIQQ',0x80000028,24,4096,0)])),(13,3,1))
        self.assertEqual(floor(macho([legacy()],6),6),(11,2,0))
        for raw in (macho([modern()],6),macho([modern()],cpu=0x01000007),macho([modern()],sub=2)):
            with self.assertRaises(ValueError):floor(raw)
    def test_bad_or_duplicate_target_and_frame_refusal(self):
        for commands in ([modern(platform=2)],[legacy(cmd=0x25)],[modern(),legacy()],[modern(),modern()],
                         [struct.pack('<II',0x32,8)],[modern(version(13,3,190))],
                         [struct.pack('<II',0x32,24)+bytes(8)],[struct.pack('<II',0x24,7)],
                         [struct.pack('<II',0x1b,8)]):
            with self.subTest(commands=commands),self.assertRaises(ValueError):floor(macho(commands))
        with self.assertRaises(ValueError):floor(macho([modern()])[:-1])
    def test_single_fat_arm64_only(self):
        raw=macho([modern()]);offset=64
        head=struct.pack('>IIIIIII',0xcafebabe,1,p.ARM64,0,offset,len(raw),4)
        wrapped=head+bytes(offset-len(head))+raw
        self.assertEqual(floor(wrapped),(13,3,1))
        for bad in (wrapped[:4]+struct.pack('>I',2)+wrapped[8:],wrapped[:8]+struct.pack('>I',0x01000007)+wrapped[12:]):
            with self.assertRaises(ValueError):floor(bad)

    def fixture(self):
        roles=p.ROLES;names=list(roles.values())+[f'lib/d{i:04d}.dylib' for i in range(1,93)]
        records={n:{'destination':n,'sourceSha256':'a'*64,'sourceSize':100} for n in names}
        plan={'format':p.FORMAT,'records':records,'entries':roles,'entryAliases':roles,'binaryCount':94,'sourceBytes':9400,'privateOnly':True}
        flags={k:False for k in ('copiedBinaryExecuted','dynamicLoadingVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted')}
        plan.update(flags);raw=json.dumps(plan,sort_keys=True,separators=(',',':')).encode()
        files={n:{'sha256':'b'*64,'sourceSha256':'a'*64,'bytes':100} for n in names}
        files[names[-1]]['bytes']+=p.TOTAL_BYTES-9400
        receipt={'format':p.FORMAT,'status':'private_copied_static_closure_verified','entries':roles,'files':files,
                 'planCanonicalSha256':p.sha(raw),'adHocSignaturesVerified':True,**flags}
        return raw,receipt

    def test_exact_94_component_inventory_and_no_combined_claim(self):
        plan,receipt=self.fixture();raw=json.dumps(receipt).encode()
        with patch.object(p,'PLAN_PIN',p.sha(plan)),patch.object(p,'RECEIPT_PIN',p.sha(raw)):
            files=p.inventory(plan,raw)
            self.assertEqual(len(files),94)
            floors={n:(12,0,0) for n in files};floors['lib/d0092.dylib']=(15,1,2)
            result=p.result(floors,files)
            self.assertEqual(result['declaredMacOSMinimum'],'15.1.2')
            self.assertEqual(result['entrypoints'],{'ffmpeg':'12.0.0','ffprobe':'12.0.0'})
            self.assertFalse(result['combinedRuntimeFloorVerified']);self.assertFalse(result['newLoaderClosureVerified'])
            with self.assertRaises(ValueError):p.inventory(plan,raw+b' ')
            del floors['bin/ffmpeg']
            with self.assertRaises(ValueError):p.result(floors,files)
        receipt['files']['bin/ffmpeg']['bytes']+=1;bad=json.dumps(receipt).encode()
        with patch.object(p,'PLAN_PIN',p.sha(plan)),patch.object(p,'RECEIPT_PIN',p.sha(bad)):
            with self.assertRaises(ValueError):p.inventory(plan,bad)

    def test_descriptor_pin_read_mismatch_before_or_after_parser(self):
        import os,stat
        from types import SimpleNamespace
        raw=macho([modern()])
        def st(inode=7,mode=stat.S_IFREG|0o700):
            return SimpleNamespace(st_dev=1,st_ino=inode,st_uid=501,st_mode=mode,st_nlink=1,
                                   st_size=len(raw),st_mtime_ns=1,st_ctime_ns=1)
        for case in ('ok','hash','swap','symlink','short'):
            before=st(mode=stat.S_IFLNK|0o700) if case=='symlink' else st()
            after=st(inode=9) if case=='swap' else before
            def pread(fd,n,o):
                self.assertEqual(fd,9)
                return b'' if case=='short' else raw[o:o+n]
            with self.subTest(case=case),patch.object(p.os,'geteuid',return_value=501),patch.object(p.os,'stat',side_effect=[before,after]) as metadata,patch.object(p.os,'open',return_value=9) as opened,patch.object(p.os,'fstat',return_value=before),patch.object(p.os,'pread',side_effect=pread),patch.object(p.os,'close') as closed:
                pin='0'*64 if case=='hash' else p.sha(raw)
                if case=='ok':
                    result,_=p.read_bound(8,'ffmpeg',pin,p.MAX_FILE,0o700,expected_size=len(raw),kind=2)
                    self.assertEqual(result,(13,3,1));opened.assert_called_once_with('ffmpeg',p.FILE_FLAGS,dir_fd=8)
                    self.assertTrue(all(c.kwargs=={'dir_fd':8,'follow_symlinks':False} for c in metadata.call_args_list))
                else:
                    with self.assertRaises(ValueError):p.read_bound(8,'ffmpeg',pin,p.MAX_FILE,0o700,expected_size=len(raw),kind=2)
                if case=='symlink':opened.assert_not_called();closed.assert_not_called()
                else:closed.assert_called_once_with(9)
