"""Pure plan/receipt, sandbox profile and silent-proof validation; no copied execution."""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import offline_private_runtime_smoke as s

MAGIC=bytes.fromhex('cffaedfe')
SYSTEM='/usr/lib/libSystem.B.dylib'


def sha(data):return hashlib.sha256(data).hexdigest()


def listing(path,commands):
    values=[(cmd,'name',dep) for cmd,dep in commands['loads']]
    if commands['identity']:values.append(('LC_ID_DYLIB','name',commands['identity']))
    rows=[str(path)+':']
    for i,(cmd,label,v) in enumerate(values):rows.extend((f'Load command {i}',f' cmd {cmd}',f' {label} {v} (offset 24)'))
    return '\n'.join(rows)+'\n'

class SmokePlan(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.legacy=self.root/'installed';self.legacy.mkdir();self.runtime=self.root/'runtime';self.runtime.mkdir(mode=0o700)
        for name in ('bin','lib'):(self.runtime/name).mkdir(mode=0o700)
        roles={'ffmpeg':'bin/ffmpeg','ffprobe':'bin/ffprobe'};records={};out={};self.commands={};self.calls=[]
        aliases={role:str(self.legacy/role) for role in roles}
        for name in (*roles.values(),'lib/d0001.dylib'):
            legacy=self.legacy/Path(name).name;raw=MAGIC+name.encode();legacy.write_bytes(raw)
            path=self.runtime/name;path.write_bytes(raw+b'relocated');path.chmod(0o700)
            commands={'loads':[['LC_LOAD_DYLIB',SYSTEM]],'rpaths':[],'identity':'@loader_path/d0001.dylib' if 'd0001' in name else None}
            if name.startswith('bin/'):commands['loads'].append(['LC_LOAD_DYLIB','@loader_path/../lib/d0001.dylib'])
            records[str(legacy)]={'destination':name,'sourceSha256':sha(raw),'sourceSize':len(raw),'after':commands}
            out[name]={'sha256':sha(raw+b'relocated'),'bytes':len(raw+b'relocated'),'sourceSha256':sha(raw)}
            self.commands[str(path)]=commands
        self.plan={'format':s.reloc.FORMAT,'records':records,'entries':aliases,'entryAliases':aliases,
                   'trustedRoots':[str(self.legacy)],'resolvedAliases':{p:p for p in aliases.values()},'binaryCount':len(records),'sourceBytes':sum(x['sourceSize'] for x in records.values()),
                   'privateOnly':True,'copiedBinaryExecuted':False,'dynamicLoadingVerified':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}
        self.receipt={'format':s.reloc.FORMAT,'status':'private_copied_static_closure_verified','files':out,
                      'planCanonicalSha256':sha(json.dumps(self.plan,sort_keys=True,separators=(',',':')).encode()),
                      'entries':roles,'adHocSignaturesVerified':True,'copiedBinaryExecuted':False,'dynamicLoadingVerified':False,
                      'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}
        self.plan_path=self.root/'plan.json';self.receipt_path=self.runtime/'RELOCATION.json'
        self.write_pins()

    def write_pins(self):
        for path,value in ((self.plan_path,self.plan),(self.receipt_path,self.receipt)):
            path.write_text(json.dumps(value));path.chmod(0o600)
        self.plan_pin=sha(self.plan_path.read_bytes());self.receipt_pin=sha(self.receipt_path.read_bytes())

    def runner(self,args):
        self.calls.append(args);tool=Path(args[0]).name
        if tool=='lipo':return 'arm64\n'
        if tool=='otool':return listing(args[-1],self.commands[args[-1]])
        self.assertEqual(tool,'codesign');self.assertIn('--verify',args);return ''

    def verify(self):return s.verify_static(self.runtime,self.plan_path,self.plan_pin,self.receipt_pin,self.runner)

    def test_exact_pins_and_static_private_graph(self):
        plan,receipt=self.verify();self.assertEqual(plan,self.plan);self.assertEqual(receipt,self.receipt)
        self.assertEqual(len(self.calls),9)
        roots=s.deny_roots(plan,[str(self.legacy)],self.runtime)
        self.assertEqual(roots,[self.legacy])
        scratch=self.root/'scratch';scratch.mkdir();profile=s.profile(self.runtime,receipt,scratch,roots)
        self.assertIn('(deny default)',profile);self.assertIn('(deny network*)',profile);self.assertNotIn('(allow file-write',profile)
        self.assertIn('(deny file-read* process-exec (subpath '+json.dumps(str(self.legacy))+'))',profile)
        self.assertIn('(literal '+json.dumps(str(self.runtime/'bin/ffmpeg'))+')',profile)
        self.assertNotIn('(subpath '+json.dumps(str(self.root))+')',profile)
        with self.assertRaises(ValueError):s.deny_roots(plan,[str(scratch)],self.runtime)

    def test_receipt_tamper_bytes_and_extra_file_refused(self):
        self.receipt['publishingPermitted']=True;self.write_pins()
        with self.assertRaises(ValueError):self.verify()
        self.receipt['publishingPermitted']=False;self.write_pins()
        path=self.runtime/'bin/ffmpeg';old=path.read_bytes();path.write_bytes(old[:-1]+b'!')
        with self.assertRaisesRegex(ValueError,'hash/size changed'):self.verify()
        path.write_bytes(old);(self.runtime/'lib/extra').write_bytes(b'a')
        with self.assertRaisesRegex(ValueError,'inventory'):self.verify()
        (self.runtime/'lib/extra').unlink();self.receipt_pin='0'*64
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.verify()

    def test_no_approval_refuses_before_runtime_path(self):
        with self.assertRaisesRegex(ValueError,'explicit authorized'):
            s.smoke('/missing','/missing','0'*64,'0'*64,[],approve=False)

class SilentProof(unittest.TestCase):
    def test_exact_video_only_frame_clock_and_version(self):
        data={'streams':[{'codec_type':'video','codec_name':'h264','pix_fmt':'yuv420p','width':32,'height':32,'avg_frame_rate':'30/1'}],
              'frames':[{'media_type':'video','best_effort_timestamp_time':x} for x in ('0','.033333','.066667')]}
        self.assertEqual(s.frame_proof(json.dumps(data).encode())['frames'],3)
        data['frames'][1]['best_effort_timestamp_time']='.05'
        with self.assertRaises(ValueError):s.frame_proof(json.dumps(data).encode())
        data['streams'].append({'codec_type':'audio'})
        with self.assertRaises(ValueError):s.frame_proof(json.dumps(data).encode())
        self.assertEqual(s.version(b'ffmpeg version fixture\nconfiguration: --enable-gpl --enable-version3\n','ffmpeg'),('fixture',True,True))
        with self.assertRaises(ValueError):s.version(b'ffmpeg version fixture\n','ffmpeg')

    def test_policy_denial_must_be_kernel_error_not_other_failure(self):
        s.require_denied(SimpleNamespace(returncode=1,stderr=b'Error: Operation not permitted'),'witness')
        for rc,err in ((0,b''),(1,b'Invalid data found'),(1,b'Connection timed out')):
            with self.assertRaises(ValueError):s.require_denied(SimpleNamespace(returncode=rc,stderr=err),'witness')

if __name__=='__main__':unittest.main()
