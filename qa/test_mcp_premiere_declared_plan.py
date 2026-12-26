"""Pure owner-approved declared-clock plan scope; no MCP SDK, Adobe, or media."""
import ast,hashlib,gzip,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from mcp_read_store import ReadFault
from qa.test_premiere_declared_clock_plan import fixture,declarations,payload,SECRET,O1,STEP
import premiere_declared_clock_plan as native
import mcp_approved_premiere_declared_plan as m

ROOT=Path(__file__).resolve().parents[1];TOKEN='e'*32
def encode(raw=None,rows=None):
    return json.dumps(payload(fixture() if raw is None else raw,rows),separators=(',',':')).encode()
class Scope(unittest.TestCase):
    def setUp(self):
        self.td=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(self.td);(self.root/'projects').mkdir(mode=0o700)
        self.stage=self.root/'mcp-media-import';self.stage.mkdir(mode=0o700)
        self.file=self.stage/(TOKEN+'.json')
    def store(self,raw):
        self.file.write_bytes(raw);self.file.chmod(0o600)
        store=m.ApprovedPremiereDeclaredPlanStore(self.root,(TOKEN,hashlib.sha256(raw).hexdigest()))
        self.addCleanup(store.close);return store
    def test_exact_same_pure_planner_for_both_revisions_and_gzip(self):
        for version in (38,45):
            for raw in (fixture(version),gzip.compress(fixture(version))):
                body=encode(raw);store=self.store(body)
                result=store.get_approved_premiere_declared_plan(TOKEN)
                self.assertEqual(result,native.preview_request(body))
                self.assertEqual([result[k] for k in ('projectRevision','fps','mediaObjectCount','cutCount')],[version,25,2,3])
                self.assertEqual(result['cuts'],[dict(zip(('mediaObjectOrdinal','startFrame','endFrameExclusive','declaredSourceInFrame','declaredSourceOutFrameExclusive'),row))
                    for row in ((1,0,4,2,6),(2,7,10,11,14),(1,10,14,5,9))])
                for key in ('originAndCapacityOperatorDeclared','sourceOffsetArithmeticOnly','sourcePathsIgnored'):self.assertIs(result[key],True)
                for key in ('sourceIdentityVerified','mediaOpened','effectsOrHostVerified','nativeImportSupported','projectModified'):self.assertIs(result[key],False)
                for private in (SECRET,'PRIVATE NAME','SYNTHETIC PRIVATE',str(self.root),'00000000-0000-4000-8000-000000000001'):self.assertNotIn(private,json.dumps(result))
    def test_origin_rebinding_and_exact_staged_refusal(self):
        rows=declarations();first=encode(rows=rows);s=self.store(first)
        before=s.get_approved_premiere_declared_plan(TOKEN)
        with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.get_approved_premiere_declared_plan('a'*32)
        after_raw=encode(rows=[dict(rows[0],originTicks=str(O1+STEP)),rows[1]])
        self.file.write_bytes(after_raw)
        with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):s.get_approved_premiere_declared_plan(TOKEN)
        s2=self.store(after_raw);after=s2.get_approved_premiere_declared_plan(TOKEN)
        self.assertEqual(after['cuts'][0]['declaredSourceInFrame'],1)
        self.assertNotEqual(before['planDigest'],after['planDigest'])
        self.file.chmod(0o644)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s2.get_approved_premiere_declared_plan(TOKEN)
        self.file.unlink();(self.stage/'unapproved').write_bytes(after_raw);self.file.symlink_to(self.stage/'unapproved')
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s2.get_approved_premiere_declared_plan(TOKEN)
    def test_unrepresented_and_malformed_refuse_before_any_other_operation(self):
        raw=fixture();rows=declarations()
        malformed=[b'{}',b'{"profile":"x","profile":"y"}',encode(raw.replace(b'<PlaybackSpeed>1',b'<PlaybackSpeed>2',1)),
                   encode(rows=[dict(rows[0],rateNumerator=30),rows[1]]),encode(rows=[dict(rows[0],path=SECRET),rows[1]]),
                   encode(rows=[dict(rows[0],originTicks=str(O1+1)),rows[1]]),json.dumps(payload(raw)|{'projectSha256':'0'*64}).encode(),
                   json.dumps(payload(raw)|{'projectBase64':'!!!!'}).encode(),encode(gzip.compress(raw)+gzip.compress(raw))]
        for body in malformed:
            with self.subTest(bodyLength=len(body)),self.assertRaisesRegex(ReadFault,'^PREMIERE_DECLARED_PLAN_UNSUPPORTED$'):
                self.store(body).get_approved_premiere_declared_plan(TOKEN)
        too_large=b'x'*(native.MAX_REQUEST+1)
        with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):self.store(too_large).get_approved_premiere_declared_plan(TOKEN)
    def test_factory_and_cli_early_return_with_only_one_tool(self):
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_premiere_declared_plan_server')
        self.assertEqual([n.name for n in ast.walk(f) if isinstance(n,ast.FunctionDef) and n is not f],['get_approved_premiere_declared_plan'])
        self.assertEqual(ast.unparse(f.body[-1]),'return server')
        mode=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=='args.approve_premiere_declared_plan is not None')
        self.assertEqual(ast.unparse(mode.body[-1]),'return 0')
        enclosing=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and mode in n.body)
        self.assertTrue(any('create_server(' in ast.unparse(n) for n in enclosing.body[enclosing.body.index(mode)+1:]))
        cli=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-premiere-declared-plan']
        self.assertEqual(len(cli),1);self.assertEqual({k.arg:ast.literal_eval(k.value) for k in cli[0].keywords}['metavar'],('STAGED_TOKEN','PLAN_REQUEST_SHA256'))
        self.assertIn("('--approve-premiere-declared-plan',('get_approved_premiere_declared_plan',),'read_only',True,False,",(ROOT/'mcp_capability_report.py').read_text())
        # Execute just the exact source factory under a fake recorder, no SDK.
        unit=ast.Module(body=[ast.parse('from __future__ import annotations').body[0],f],type_ignores=[])
        class Recorder:
            def __init__(self,name,instructions):self.name=name;self.instructions=instructions;self.tools={}
            def tool(self,annotations):
                def add(fn):self.tools[fn.__name__]=(fn,annotations);return fn
                return add
        class ToolError(Exception):pass
        env={'ScopedToolServer':Recorder,'ToolAnnotations':lambda **kw:kw,'ReadFault':ReadFault,'ToolError':ToolError}
        exec(compile(ast.fix_missing_locations(unit),'<synthetic-factory>','exec'),env)
        factory=env['create_premiere_declared_plan_server']
        with self.assertRaisesRegex(TypeError,'Explicit operator approval'):factory(object())
        store=self.store(encode());server=factory(store)
        self.assertEqual(set(server.tools),{'get_approved_premiere_declared_plan'})
        self.assertIn('no ordinary projects',server.instructions)
        fn,flags=server.tools['get_approved_premiere_declared_plan']
        self.assertEqual(flags,{'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False})
        self.assertEqual(fn(TOKEN),native.preview_request(encode()))
        with self.assertRaisesRegex(ToolError,'NOT_APPROVED'):fn('a'*32)
if __name__=='__main__':unittest.main()
