"""Pure plan/receipt, sandbox profile and silent-proof validation; no copied execution."""
import hashlib
import io
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch,Mock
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

class GuardDiagnostic(unittest.TestCase):
    def setUp(self):
        self.ok={'outsideCPU':100,'freePercent':70,'rssMiB':200,'outsideWorkers':False,
                 'childNice':15,'diskGiB':100,'stageBytes':0,'maxStageFileBytes':0}

    def check_denied(self,field,value,phase):
        stats={**self.ok,field:value,'pid':12345,'processName':'private-process','path':'/private/user/path'}
        starting=phase=='before-start'
        self.assertEqual(s.guard.violated_field(stats,starting),field)
        with self.assertRaisesRegex(ValueError,'^'+s.guard.ERROR+'$'):s.guard.enforce(stats,starting)
        with patch.object(s.guard,'sample',return_value=stats) as sampled:
            with self.assertRaises(s.SmokeGuardBlocked) as caught:s.guard_checkpoint(Path('/private/scratch'),'silent-encode',phase,1234)
        self.assertEqual(sampled.call_count,1)
        detail=caught.exception.evidence
        self.assertEqual([detail['stage'],detail['phase'],detail['violatedField']],['silent-encode',phase,field])
        self.assertEqual(detail['sample'][field],value)
        self.assertEqual(set(detail['sample']),set(s.GUARD_FIELDS))
        self.assertNotIn('private',json.dumps(detail));self.assertNotIn('pid',json.dumps(detail))
        self.assertEqual(str(caught.exception),s.guard.ERROR)

    def test_exact_unchanged_guard_limits_start_and_active(self):
        for phase,limits in (('before-start',(185,65)),('child-active',(200,45)),('after-exit',(200,45))):
            stats={**self.ok,'outsideCPU':limits[0],'freePercent':limits[1]}
            with patch.object(s.guard,'sample',return_value=stats):s.guard_checkpoint(Path('.'),'frame-probe',phase)
            self.check_denied('outsideCPU',limits[0]+1,phase)
            self.check_denied('freePercent',limits[1]-1,phase)
        for field,value in (('rssMiB',3073),('stageBytes',96*1024**2+1),('maxStageFileBytes',16*1024**2+1),('diskGiB',1.99),('outsideWorkers',True),('childNice',11)):
            self.check_denied(field,value,'child-active')
        # The existing guard ignores child nice on startup, but never after it.
        s.guard.enforce({**self.ok,'childNice':0},True)
        self.check_denied('childNice',0,'child-active')

    def test_unavailable_sample_is_generic_and_no_private_exception_text(self):
        with patch.object(s.guard,'sample',side_effect=OSError('/private/path process details')):
            with self.assertRaises(s.SmokeGuardBlocked) as caught:s.guard_checkpoint(Path('.'),'version-primary','before-start')
        self.assertEqual(caught.exception.evidence,{'stage':'version-primary','phase':'before-start','violatedField':'sampleUnavailable','sample':None,'sampleAvailable':False})
        self.assertEqual(str(caught.exception),s.guard.ERROR)

    def test_cli_blocked_diagnostic_still_exit_one(self):
        error=s.SmokeGuardBlocked('version-secondary','before-start',{**self.ok,'freePercent':64},'freePercent')
        out=io.StringIO()
        with patch.object(s,'smoke',side_effect=error),redirect_stdout(out):
            self.assertEqual(s.main(['/unused','/unused','0'*64,'0'*64,'--deny-original-root','/unused']),1)
        report=json.loads(out.getvalue())
        self.assertEqual(report['reason'],s.guard.ERROR);self.assertEqual(report['status'],'blocked')
        self.assertEqual(report['resourceGuard'],error.evidence)
        self.assertFalse(report['independentEditorRuntimeVerified']);self.assertFalse(report['publishingPermitted'])

    def test_before_start_denial_never_spawns_or_retries(self):
        with patch.object(s,'verify_bytes'),patch.object(s.guard,'sample',return_value={**self.ok,'freePercent':64}) as sampled,patch.object(s.subprocess,'Popen') as launch:
            with self.assertRaises(s.SmokeGuardBlocked) as caught:s.guarded_command(Path('.'),{},Path('.'),[],'ffmpeg',['-version'],stage='version-primary')
        self.assertEqual(caught.exception.evidence['violatedField'],'freePercent');sampled.assert_called_once();launch.assert_not_called()

    def test_active_denial_kills_only_fake_launched_child_without_retry(self):
        # Owned anonymous pipes only; there is never a real spawned process.
        peer_fds=[];streams=[]
        for mode in ('wb','rb','rb'):
            r,w=os.pipe();file,peer=(w,r) if mode=='wb' else (r,w)
            streams.append(os.fdopen(file,mode));peer_fds.append(peer)
        self.addCleanup(lambda:[os.close(fd) for fd in peer_fds])
        proc=Mock();proc.stdin,proc.stdout,proc.stderr=streams;proc.pid=1234;proc.poll.side_effect=[None,None,0]
        with patch.object(s,'verify_bytes'),patch.object(s.Path,'is_file',return_value=True),patch.object(s.guard,'sample',side_effect=[self.ok,{**self.ok,'childNice':0}]) as sampled,patch.object(s.subprocess,'Popen',return_value=proc) as launch:
            with self.assertRaises(s.SmokeGuardBlocked) as caught:s.guarded_command(Path('.'),{'files':{}},Path('.'),[],'ffmpeg',['-version'],stage='version-primary')
        self.assertEqual(caught.exception.evidence['phase'],'child-active');self.assertEqual(caught.exception.evidence['violatedField'],'childNice')
        self.assertEqual(sampled.call_count,2);launch.assert_called_once();proc.kill.assert_called_once();proc.wait.assert_called_once()
        self.assertTrue(all(x.closed for x in streams))


class TimeoutDiagnostic(unittest.TestCase):
    def fake_child(self,running):
        # Real parent-owned pipe descriptors, never a spawned child. Keep
        # output writer peers open to simulate a drain still pending.
        peers=[];streams=[]
        for mode in ('wb','rb','rb'):
            r,w=os.pipe();file,peer=(w,r) if mode=='wb' else (r,w)
            streams.append(os.fdopen(file,mode));peers.append(peer)
        self.addCleanup(lambda:[os.close(fd) for fd in peers])
        self.addCleanup(lambda:[x.close() for x in streams if not x.closed])
        proc=Mock();proc.stdin,proc.stdout,proc.stderr=streams;proc.pid=12345
        proc.returncode=-9 if running else 0
        proc.poll.return_value=None if running else 0
        proc.wait.return_value=proc.returncode
        return proc,streams

    def deadline(self,proc,streams,stage,limit,times):
        selector=Mock();selector.get_map.return_value={'pending':1};selector.select.return_value=[]
        with patch.object(s,'verify_bytes'),patch.object(s.Path,'is_file',return_value=True),patch.object(s,'guard_checkpoint') as checkpoint,patch.object(s.time,'monotonic',side_effect=times),patch.object(s.selectors,'DefaultSelector',return_value=selector),patch.object(s.subprocess,'Popen',return_value=proc) as launch:
            with self.assertRaises(s.SmokeTimeout) as caught:
                s.guarded_command(Path('.'),{'files':{}},Path('.'),[],'ffmpeg',['-version'],stage=stage,timeout=limit)
        self.assertEqual(str(caught.exception),'private runtime smoke timeout')
        launch.assert_called_once()
        self.assertEqual(checkpoint.call_args_list[0].args,(Path('.'),stage,'before-start'))
        proc.wait.assert_called_once_with(timeout=s.TIMEOUT_CLEANUP_SECONDS)
        selector.close.assert_called_once()
        self.assertTrue(all(x.closed for x in streams))
        self.assertNotIn('12345',json.dumps(caught.exception.evidence))
        self.assertNotIn('private path',json.dumps(caught.exception.evidence))
        return caught.exception.evidence,checkpoint

    def test_active_deadline_unchanged_kills_waits_own_child(self):
        proc,streams=self.fake_child(True)
        # At exactly 15s the preexisting strict > comparison still allows
        # the guarded iteration. At 15.01s it fails; never launches anew.
        evidence,checkpoint=self.deadline(proc,streams,'version-primary',15,[0,15,15.01])
        self.assertEqual(checkpoint.call_count,2)
        self.assertEqual(checkpoint.call_args_list[1].args,(Path('.'),'version-primary','child-active',12345))
        proc.kill.assert_called_once_with()
        self.assertEqual(evidence,{'stage':'version-primary','phase':'child-active','deadlineSeconds':15,
                                  'ownChildKillRequested':True,'ownChildWaitVerified':True,'parentDescriptorsClosedVerified':True})

    def test_exit_then_open_pipe_deadline_does_not_signal(self):
        proc,streams=self.fake_child(False)
        evidence,checkpoint=self.deadline(proc,streams,'loopback-denial',5,[0,5.01])
        proc.kill.assert_not_called()
        checkpoint.assert_called_once()
        self.assertEqual(evidence,{'stage':'loopback-denial','phase':'pipe-drain-after-exit','deadlineSeconds':5,
                                  'ownChildKillRequested':False,'ownChildWaitVerified':True,'parentDescriptorsClosedVerified':True})

    def test_cleanup_error_not_misreported_as_reaped_or_leaked(self):
        proc,streams=self.fake_child(True)
        proc.kill.side_effect=PermissionError('/private path secret')
        proc.wait.side_effect=s.subprocess.TimeoutExpired('/private path secret',2)
        evidence,_=self.deadline(proc,streams,'silent-encode',15,[0,15.1])
        self.assertFalse(evidence['ownChildKillRequested'])
        self.assertFalse(evidence['ownChildWaitVerified'])
        self.assertEqual(evidence['phase'],'child-active')

    def test_wait_must_return_matching_exit_code(self):
        proc,streams=self.fake_child(True)
        proc.wait.return_value=None
        evidence,_=self.deadline(proc,streams,'frame-probe',15,[0,15.1])
        self.assertTrue(evidence['ownChildKillRequested'])
        self.assertFalse(evidence['ownChildWaitVerified'])

    def test_descriptor_close_error_reports_unverified_but_never_leaks(self):
        error=s.SmokeTimeout('frame-probe','child-active',15)
        selector=Mock();selector.close.side_effect=OSError('/private path secret')
        stream=Mock();stream.closed=False;stream.close.side_effect=OSError('/private path secret')
        next_stream=Mock();next_stream.closed=False
        next_stream.close.side_effect=lambda:setattr(next_stream,'closed',True)
        error.close_descriptors(selector,(stream,next_stream))
        self.assertFalse(error.evidence['parentDescriptorsClosedVerified'])
        stream.close.assert_called_once()
        next_stream.close.assert_called_once()
        self.assertNotIn('private path',json.dumps(error.evidence))

    def test_cli_timeout_blocked_fixed_keys_no_raw_evidence(self):
        error=s.SmokeTimeout('/private path secret','arbitrary stdout text',987654321)
        out=io.StringIO()
        with patch.object(s,'smoke',side_effect=error),redirect_stdout(out):
            self.assertEqual(s.main(['/unused','/unused','0'*64,'0'*64,'--deny-original-root','/unused']),1)
        report=json.loads(out.getvalue())
        self.assertEqual(report['reason'],'private runtime smoke timeout')
        self.assertEqual(report['status'],'blocked')
        self.assertEqual(report['timeout'],{'stage':'unknown','phase':'unknown','deadlineSeconds':None,
                                            'ownChildKillRequested':False,'ownChildWaitVerified':False,'parentDescriptorsClosedVerified':False})
        self.assertFalse(report['independentEditorRuntimeVerified'])
        self.assertFalse(report['cleanMacVerified'])
        self.assertFalse(report['redistributionRightsVerified'])
        self.assertFalse(report['publishingPermitted'])

if __name__=='__main__':unittest.main()
