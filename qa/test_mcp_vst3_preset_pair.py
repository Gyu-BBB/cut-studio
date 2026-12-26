"""Pure synthetic staged-pair and exact CLI/factory scope tests; no SDK/host."""
import ast,hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import mcp_approved_vst3_preset_pair as m
from mcp_read_store import ReadFault
from qa.test_vst3_preset_envelope import authored,request,A,B
import vst3_preset_envelope as native

ROOT=Path(__file__).resolve().parents[1];TOKEN='e'*32
STATE=b'PRIVATE_STATE_BYTES file:///never-opened';INFO=b'opaque private metadata'
def fixture(cid=A,comp=STATE,info=INFO,cont=b''):
    return authored(cid,[(b'Comp',comp),(b'Cont',cont),(b'Info',info)])
class Scope(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root/'projects').mkdir(mode=0o700)
        self.stage=self.root/'mcp-media-import';self.stage.mkdir(mode=0o700)
        self.file=self.stage/(TOKEN+'.v3p1')
    def store(self,raw):
        self.file.write_bytes(raw);self.file.chmod(0o600)
        s=m.ApprovedVst3PresetPairStore(self.root,(TOKEN,hashlib.sha256(raw).hexdigest()))
        self.addCleanup(s.close);return s
    def test_native_exact_redacted_four_pairs(self):
        a=fixture();pairs=[(a,True,True,True,['identical']*3),
            (fixture(info=b'new'),True,False,True,['identical','identical','different']),
            (authored(A,[(b'Comp',b'changed')]),True,False,False,['different','only-a','only-a']),
            (fixture(B),False,False,None,['different-processor']*3)]
        for b,same,samefile,match,statuses in pairs:
            raw=request(a,b);store=self.store(raw)
            with patch.object(native,'analyze',wraps=native.analyze) as called:
                result=store.get_approved_vst3_preset_pair_preflight(TOKEN)
                called.assert_called_once_with(raw)
            self.assertEqual((result['sameProcessorClassDeclaration'],result['sameFileBytes'],result['opaqueStateBytesMatch']),(same,samefile,match))
            self.assertEqual([r['kind'] for r in result['chunkComparisons']],['Comp','Cont','Info'])
            self.assertEqual([r['status'] for r in result['chunkComparisons']],statuses)
            self.assertEqual((result['aChunkCount'],result['bChunkCount']),(3,1 if b==pairs[2][0] else 3))
            for key in ('stateDecoded','processorIdentityVerified','pluginLoaded','hostCompatibilityVerified','effectApplied','projectWritten','pathsReturned','classIdsReturned','rawStateReturned','grantsApproval'):
                self.assertIs(result[key],False)
            serialized=json.dumps(result)
            for private in (A,B,STATE.decode(),INFO.decode(),str(self.root),hashlib.sha256(a).hexdigest(),TOKEN):self.assertNotIn(private,serialized)
            self.assertEqual(self.file.read_bytes(),raw)
    def test_malformed_and_single_pair_refused(self):
        a=fixture()
        for raw in (request(a),request(a,a)[:-1],request(a,a)+b'x',request(a,a).replace(b'V3P1',b'bad!',1),request(a,fixture('0'*32)),request(a,authored(A,[(b'Cont',b'no')])),request(a,authored(A,[(b'Comp',b'')]))):
            with self.assertRaisesRegex(ReadFault,'^VST3_PRESET_PAIR_UNSUPPORTED$'):self.store(raw).get_approved_vst3_preset_pair_preflight(TOKEN)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):self.store(b'x'*(native.MAX_REQUEST+1)).get_approved_vst3_preset_pair_preflight(TOKEN)
    def test_exact_approval_and_stable_source_boundary(self):
        raw=request(fixture(),fixture());s=self.store(raw)
        with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.get_approved_vst3_preset_pair_preflight('a'*32)
        self.file.write_bytes(request(fixture(),fixture(comp=b'altered')))
        with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):s.get_approved_vst3_preset_pair_preflight(TOKEN)
        self.file.write_bytes(raw);self.file.chmod(0o644)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s.get_approved_vst3_preset_pair_preflight(TOKEN)
        self.file.unlink();other=self.stage/'other';other.write_bytes(raw);other.chmod(0o600);self.file.symlink_to(other)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s.get_approved_vst3_preset_pair_preflight(TOKEN)
        self.file.unlink();os.link(other,self.file)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s.get_approved_vst3_preset_pair_preflight(TOKEN)
    def test_exact_factory_cli_only_one_tool(self):
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text());f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_vst3_preset_pair_server')
        self.assertEqual([n.name for n in ast.walk(f) if isinstance(n,ast.FunctionDef) and n is not f],['get_approved_vst3_preset_pair_preflight'])
        mode=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=='args.approve_vst3_preset_pair is not None')
        self.assertEqual(ast.unparse(mode.body[-1]),'return 0')
        parent=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and mode in n.body)
        self.assertTrue(any('create_server(' in ast.unparse(n) for n in parent.body[parent.body.index(mode)+1:]))
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-vst3-preset-pair']
        self.assertEqual(len(calls),1);self.assertEqual({k.arg:ast.literal_eval(k.value) for k in calls[0].keywords}['metavar'],('STAGED_TOKEN','PAIR_SHA256'))
        unit=ast.Module(body=[ast.parse('from __future__ import annotations').body[0],f],type_ignores=[])
        class Recorder:
            def __init__(self,name,instructions):self.instructions=instructions;self.tools={}
            def tool(self,annotations):
                def add(fn):self.tools[fn.__name__]=(fn,annotations);return fn
                return add
        class ToolError(Exception):pass
        env={'ScopedToolServer':Recorder,'ToolAnnotations':lambda **kw:kw,'ReadFault':ReadFault,'ToolError':ToolError}
        exec(compile(ast.fix_missing_locations(unit),'<synthetic-factory>','exec'),env)
        factory=env['create_vst3_preset_pair_server']
        with self.assertRaises(TypeError):factory(object())
        raw=request(fixture(),fixture());server=factory(self.store(raw));self.assertEqual(set(server.tools),{'get_approved_vst3_preset_pair_preflight'})
        fn,flags=server.tools['get_approved_vst3_preset_pair_preflight'];self.assertEqual(flags,{'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False})
        self.assertEqual(fn(TOKEN),m.assess(raw));self.assertIn('no ordinary projects',server.instructions)
        with self.assertRaisesRegex(ToolError,'NOT_APPROVED'):fn('a'*32)
if __name__=='__main__':unittest.main()
