"""Graph-only readiness tests; no SDK, registry, source media, or capture."""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import frame_bin_copy
from mcp_approved_frame_bin_readiness import ApprovedFrameBinReadinessStore,ReadinessFault


ROOT=Path(__file__).resolve().parents[1]
PID='a'*32
AID='b'*32
SECRET='PRIVATE-NAME'


def fixture():
    return {'version':1,'id':PID,'name':SECRET,'width':1280,'height':720,'fps':30,
        'assets':[{'id':AID,'name':SECRET,'type':'image','duration':5.0,'width':1280,'height':720,
                   'hasAudio':False,'url':'/media/'+AID}],
        'tracks':[{'id':'track1','type':'visual','muted':False,'name':SECRET}],
        'clips':[{'id':'clip1','trackId':'track1','kind':'image','assetId':AID,'start':0,'duration':1,
                  'sourceIn':0,'x':.5,'y':.5}]}


def rev(p):
    raw=json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    return 'sha256:'+hashlib.sha256(raw).hexdigest()


class FrameBinReadinessQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.file=self.projects/(PID+'.cutstudio.json')
    def write(self,p):
        self.file.write_text(json.dumps(p));self.file.chmod(0o600)
    def open(self,p,frame=0):
        self.write(p);r=rev(p)
        store=ApprovedFrameBinReadinessStore(self.root,(PID,frame,r))
        self.addCleanup(store.close);return store,r

    def test_readiness_no_media_or_token(self):
        p=fixture();s,r=self.open(p);before=self.file.read_bytes()
        with patch.object(frame_bin_copy,'snapshot',side_effect=AssertionError('no snapshot')),patch.object(frame_bin_copy,'offer',side_effect=AssertionError('no token')):
            result=s.get_approved_frame_bin_readiness(PID,0,r)
            self.assertEqual(result,{'kind':'approved_frame_bin_graph_readiness','width':1280,'height':720,'fps':30,
                'frame':0,'activeLayerCount':1,'activeSourceCount':1,'graphPlanAccepted':True,'copyOnly':True,
                'readyForNativeValidation':True,'registryRead':False,'sourcePixelsRead':False,'nativePreviewExecuted':False,
                'captureAuthorized':False,'projectWritten':False})
            self.assertEqual(s.get_approved_frame_bin_readiness(PID,0,r),result)
        self.assertEqual(before,self.file.read_bytes())
        self.assertEqual(set(self.root.iterdir()),{self.projects})
        for secret in (SECRET,PID,AID,r,str(self.root),'track1','clip1'):
            self.assertNotIn(secret,json.dumps(result))

    def test_wrong_scope_stale_and_unsafe_refused(self):
        p=fixture();s,r=self.open(p)
        with patch.object(s,'_approved_raw',side_effect=AssertionError('no read')):
            for pid,frame,revision in (('c'*32,0,r),(PID,1,r),(PID,0,'sha256:'+'0'*64),(PID,True,r),('../x',0,r)):
                with self.assertRaises(ReadinessFault):s.get_approved_frame_bin_readiness(pid,frame,revision)
        p['name']='changed';self.write(p)
        with self.assertRaisesRegex(ReadinessFault,'REVISION_MISMATCH'):s.get_approved_frame_bin_readiness(PID,0,r)
        self.write(fixture());self.file.chmod(0o666)
        with self.assertRaisesRegex(ReadinessFault,'UNAVAILABLE'):s.get_approved_frame_bin_readiness(PID,0,r)
        self.file.chmod(0o600);self.file.unlink();self.file.symlink_to(self.projects/'missing')
        with self.assertRaisesRegex(ReadinessFault,'UNAVAILABLE'):s.get_approved_frame_bin_readiness(PID,0,r)
        self.file.unlink();os.mkfifo(self.file,0o600)
        with self.assertRaisesRegex(ReadinessFault,'UNAVAILABLE'):s.get_approved_frame_bin_readiness(PID,0,r)

    def test_graph_scope_refusals(self):
        cases=[]
        for mutation in (
            lambda p:p.update(version=3),
            lambda p:p.update(unknown=True),
            lambda p:p['clips'][0].update(rotation=1),
            lambda p:p['clips'][0].update(effects=['blur']),
            lambda p:p['clips'][0].update(assetId='missing'),
            lambda p:p['clips'][0].update(duration=.01),
            lambda p:p['assets'][0].update(hasAudio=True),
            lambda p:p['tracks'][0].update(muted=True),
            lambda p:p['assets'].append(copy.deepcopy(p['assets'][0]))):
            p=fixture();mutation(p);cases.append(p)
        for p in cases:
            s,r=self.open(p)
            with self.assertRaisesRegex(ReadinessFault,'FRAME_BIN_GRAPH_SCOPE'):
                s.get_approved_frame_bin_readiness(PID,0,r)
        s,r=self.open(fixture(),30)
        with self.assertRaisesRegex(ReadinessFault,'FRAME_BIN_GRAPH_SCOPE'):
            s.get_approved_frame_bin_readiness(PID,30,r)

    def test_second_read_detects_change(self):
        p=fixture();s,r=self.open(p)
        raw=self.file.read_bytes()
        with patch.object(s,'_approved_raw',side_effect=[raw,raw+b' ']):
            with self.assertRaisesRegex(ReadinessFault,'FRAME_BIN_PROJECT_CHANGED'):
                s.get_approved_frame_bin_readiness(PID,0,r)

    def test_factory_and_exclusive_cli_static(self):
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_frame_bin_readiness_server')
        self.assertEqual([n.name for n in ast.walk(f) if isinstance(n,ast.FunctionDef) and n is not f],
                         ['get_approved_frame_bin_readiness'])
        self.assertEqual(ast.unparse(f.body[-1]),'return server')
        mode=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=='args.approve_frame_bin_readiness is not None')
        self.assertEqual(ast.unparse(mode.body[-1]),'return 0')
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-frame-bin-readiness']
        self.assertEqual(len(calls),1)
        self.assertEqual({k.arg:ast.literal_eval(k.value) for k in calls[0].keywords}['metavar'],('PROJECT_ID','FRAME','REVISION'))
        contracts=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_contracts' for t in n.targets))
        binding={k.value:v for k,v in zip(contracts.value.keys,contracts.value.values)}['get_approved_frame_bin_readiness']
        self.assertIn('ApprovedFrameBinReadinessArguments.__required_keys__',ast.unparse(binding))
        self.assertIn('INVALID_FRAME_BIN_READINESS_ARGUMENTS',ast.unparse(binding))
        self.assertIn("('--approve-frame-bin-readiness',('get_approved_frame_bin_readiness',),'read_only',True,False",(ROOT/'mcp_capability_report.py').read_text())
        # Exercise only the isolated factory AST with a fake recorder, not SDK.
        unit=ast.Module(body=[ast.parse('from __future__ import annotations').body[0],f],type_ignores=[])
        class Recorder:
            def __init__(self,name,instructions):self.tools={}
            def tool(self,annotations):
                def add(fn):self.tools[fn.__name__]=(fn,annotations);return fn
                return add
        class ToolError(Exception):pass
        env={'ScopedToolServer':Recorder,'ToolAnnotations':lambda **kw:kw,'ToolError':ToolError}
        exec(compile(ast.fix_missing_locations(unit),'<synthetic-factory>','exec'),env)
        factory=env[f.name]
        with self.assertRaises(TypeError):factory(object())
        s,r=self.open(fixture());server=factory(s)
        self.assertEqual(set(server.tools),{'get_approved_frame_bin_readiness'})
        fn,flags=server.tools['get_approved_frame_bin_readiness']
        self.assertEqual(flags,{'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False})
        self.assertEqual(fn(PID,0,r),s.get_approved_frame_bin_readiness(PID,0,r))
        with self.assertRaises(ToolError):fn(PID,1,r)
        with self.assertRaises(TypeError):fn(PID,0,r,path='private')
