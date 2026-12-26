"""Pure static source-witness contract; no app or runtime execution."""
import ast
import hashlib
import json
import re
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/'qa/held_offline_source_slots_acceptance.py'


class HeldSourceSlots(unittest.TestCase):
    def test_bound_archive_pins_and_commands(self):
        code=FILE.read_text();tree=ast.parse(code)
        assignments={t.id:n.value for n in tree.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name)}
        # Frozen roots are opaque placeholders for this pure read-only test.
        env={'OLD':'old','NEW':'new'}
        node=ast.Expression(assignments['FROZEN'])
        pins=eval(compile(node,str(FILE),'eval'),{'__builtins__':{}},env)
        self.assertEqual([(p['count'],p['archiveBytes'],p['expanded']) for p in pins],[(523,1691049,5370157),(545,1794268,5683627)])
        self.assertEqual([p['version'] for p in pins],['0.191.0','0.192.0'])
        self.assertNotEqual(pins[0]['archiveSha256'],pins[1]['archiveSha256'])
        for p in pins:
            for k in ('archiveSha256','manifestSha256','inventorySha256'):self.assertRegex(p[k],r'^[0-9a-f]{64}$')
        for index,p in enumerate(pins):
            raw=(ROOT/'qa'/f'frozen-source-slot-{index}.json').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),p['manifestSha256'])
            doc=json.loads(raw)
            self.assertEqual(doc['revision'],p['revision'])
            self.assertEqual(len(doc['files'])+1,p['count'])
            inventory=json.dumps(doc['files'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
            self.assertEqual(hashlib.sha256(inventory).hexdigest(),p['inventorySha256'])
        for token in ('frozen_members(i,pin,source)','exact_archive(path,pin,captured_members)',
                      'archive_check(path,pin)',"slots.prepare(root,path,pin['archiveSha256'],approved=True)",
                      'networkDenied',"qaCompleted':False","runtimeExecuted':False",'ownedScratchRemoved',
                      'start_new_session=True','os.WNOWAIT','guard.enforce(sample,starting)','fresh_idle',
                      "'gitExecuted':False","'productPackagerExecuted':False","'wholeCheckoutCleanVerified':False"):
            self.assertIn(token,code)
        for forbidden in ('os.system(','source.build(','source.run_git','clean_head(','proc.poll(', 'GIT_BASE','cat-file'):
            self.assertNotIn(forbidden,code)
    def test_independent_gate_refusal_count_and_no_runtime(self):
        code=FILE.read_text();tree=ast.parse(code)
        funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
        self.assertIn('refusals',funcs);self.assertIn('archive_check',funcs);self.assertIn('verify_independent',funcs)
        self.assertIn('counts==9',ast.get_source_segment(code,funcs['refusals']))
        archive=ast.get_source_segment(code,funcs['archive_check'])
        self.assertIn('io.BytesIO(raw)',archive);self.assertIn("pin['archiveSha256']",archive)
        self.assertNotIn('source.checked',archive)
        for forbidden in ('/api/','server.py','ffmpeg','ffprobe','subprocess.run('):
            self.assertNotIn(forbidden,ast.get_source_segment(code,funcs['main']))

    def test_guard_probe_output_cap_and_never_signal_reaped(self):
        code=FILE.read_text();tree=ast.parse(code)
        defs=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='GuardProbes' or
              isinstance(n,ast.FunctionDef) and n.name=='peek_exit']
        for mode in ('success','overflow','alreadyReaped'):
            out=Mock();err=Mock();out.fileno.return_value=10;err.fileno.return_value=11
            proc=Mock(pid=42,stdout=out,stderr=err,returncode=None)
            def wait(timeout):
                proc.returncode=0
                return 0
            proc.wait.side_effect=wait
            class Select:
                def __init__(self):self.members=[]
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def register(self,f,_):self.members.append(f)
                def unregister(self,f):self.members.remove(f)
                def get_map(self):return self.members
                def select(self,_):return [(SimpleNamespace(fileobj=f),1) for f in self.members[:]]
            reads={10:0,11:0}
            def read(fd,count):
                reads[fd]+=1
                if mode=='overflow' and fd==10:return b'x'*count
                if mode=='alreadyReaped' and fd==10:
                    proc.returncode=9
                    raise OSError('mock already reaped')
                return b'ok' if fd==10 and reads[fd]==1 else b''
            osmock=Mock(P_PID=1,WEXITED=2,WNOHANG=4,WNOWAIT=8,CLD_EXITED=1)
            osmock.getpgid.return_value=osmock.getsid.return_value=42
            osmock.waitid.return_value=SimpleNamespace(si_pid=42,si_status=0,si_code=1)
            osmock.read.side_effect=read
            def need(ok):
                if not ok:raise ValueError('refused')
            env={'need':need,'GUARD_COMMANDS':(['/usr/bin/memory_pressure','-Q'],),'PROBE_ENV':{},
                 'subprocess':SimpleNamespace(Popen=Mock(return_value=proc),PIPE=-1,DEVNULL=-2),
                 'selectors':SimpleNamespace(DefaultSelector=Select,EVENT_READ=1),'os':osmock,
                 'time':SimpleNamespace(monotonic=lambda:0)}
            exec(compile(ast.Module(body=defs,type_ignores=[]),str(FILE),'exec'),env)
            guard=env['GuardProbes']()
            if mode=='success':
                self.assertEqual(guard.check_output(['/usr/bin/memory_pressure','-Q'],timeout=3),b'ok')
                osmock.killpg.assert_not_called();self.assertTrue(guard.clean)
                osmock.waitid.assert_called_with(1,42,14)
            else:
                with self.assertRaises((ValueError,OSError)):
                    guard.check_output(['/usr/bin/memory_pressure','-Q'],timeout=3)
                self.assertFalse(guard.clean)
                if mode=='overflow':osmock.killpg.assert_called_once_with(42,9)
                else:osmock.killpg.assert_not_called()
            self.assertIsNone(guard.active)

if __name__=='__main__':unittest.main()
