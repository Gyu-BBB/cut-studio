"""Pure exact staged metadata-only checkpoint; no SDK, Premiere or media."""
import ast,base64,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

from mcp_read_store import ReadFault
import mcp_approved_premiere_copy_capture as m
from premiere_host_capture import INITIAL,EDITED,expected
from qa import premiere_host_acceptance as h

ROOT=Path(__file__).resolve().parents[1];TOKEN='b'*32
def capture(rows=INITIAL):return json.dumps(expected(rows)).encode()
def pack(before=None,after=None):
    return json.dumps({'schema':m.SCHEMA,
        'originalBeforeBase64':base64.b64encode(capture() if before is None else before).decode(),
        'copyBeforeEditBase64':base64.b64encode(capture() if after is None else after).decode()}).encode()
class Checkpoint(unittest.TestCase):
    def test_shared_oracle_exact_and_blocked(self):
        self.assertIs(h.evidence,__import__('premiere_host_capture').evidence)
        for before,after,want in ((capture(),capture(),(True,True)),(capture(EDITED),capture(),(False,True)),
                                  (capture(),capture(EDITED),(True,False)),(capture(EDITED),capture(EDITED),(False,False))):
            row=m.check_pair(pack(before,after))
            self.assertEqual((row['originalBeforeMetadataMatches'],row['copyBeforeEditMetadataMatches']),want)
            self.assertIs(row['fixedCaptureMetadataMatches'],all(want))
            self.assertIs(row['manualIdentityCheckStillRequired'],True)
            for k in ('hostRunIndependentlyVerified','copyFileIdentityVerified','nativeProjectFormatImplemented',
                      'editAuthorized','editApplied','mediaRead','pathsReturned'):self.assertIs(row[k],False)
            self.assertNotIn('source-a',json.dumps(row))
        # Normalized source IDs follow existing independent oracle exactly.
        d=expected(INITIAL);d['sources'][0]['name']='PRIVATE-NEVER-RETURN.mp4'
        row=m.check_pair(pack(after=json.dumps(d).encode()))
        self.assertFalse(row['fixedCaptureMetadataMatches']);self.assertNotIn('PRIVATE',json.dumps(row))
        d=expected(INITIAL);d['sources'][0]['name'],d['sources'][1]['name']=d['sources'][1]['name'],d['sources'][0]['name']
        for c in d['cuts']:c['sourceId']='src2' if c['sourceId']=='src1' else 'src1'
        self.assertTrue(m.check_pair(pack(after=json.dumps(d).encode()))['fixedCaptureMetadataMatches'])
    def test_malformed_never_treated_as_valid_mismatch(self):
        obj=json.loads(pack());d=expected(INITIAL);d['sources'][0]['name']='/private/file.mp4'
        bad=[b'{}',b'null',b'{"schema":"x","schema":"y"}',b'x'*(m.MAX_PAIR+1),
             json.dumps({**obj,'path':'PRIVATE'}).encode(),
             json.dumps({**obj,'originalBeforeBase64':True}).encode(),
             json.dumps({**obj,'copyBeforeEditBase64':'AB=='}).encode(),
             json.dumps({**obj,'copyBeforeEditBase64':obj['copyBeforeEditBase64']+'\n'}).encode(),
             pack(b''),pack(b'\xff'),pack(b'x'*(m.MAX_CAPTURE+1)),
             pack(after=json.dumps(d).encode()),pack(after=capture().replace(b'"width": 1280',b'"width": 1280,"width":1280')),
             pack(after=capture().replace(b'"audio", ',b''))]
        for raw in bad:
            with self.subTest(length=len(raw)),self.assertRaisesRegex(ReadFault,'^'+m.ERROR+'$'):m.check_pair(raw)
    def test_exact_private_staged_approval_boundary(self):
        raw=pack();pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700);stage=root/'mcp-media-import';stage.mkdir(mode=0o700)
            f=stage/(TOKEN+'.json');f.write_bytes(raw);f.chmod(0o600)
            store=m.ApprovedPremiereCopyCaptureStore(root,(TOKEN,pin))
            try:
                self.assertEqual(store.get_approved_premiere_copy_capture_preflight(TOKEN),m.check_pair(raw))
                with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):store.get_approved_premiere_copy_capture_preflight('a'*32)
                f.write_bytes(pack(after=capture(EDITED)))
                with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):store.get_approved_premiere_copy_capture_preflight(TOKEN)
                f.write_bytes(raw);f.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):store.get_approved_premiere_copy_capture_preflight(TOKEN)
                f.unlink();(stage/'private-other').write_bytes(raw);f.symlink_to(stage/'private-other')
                with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):store.get_approved_premiere_copy_capture_preflight(TOKEN)
            finally:store.close()
    def test_separate_mutually_exclusive_mode_source(self):
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        cli=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument'
             and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-premiere-copy-capture']
        self.assertEqual(len(cli),1)
        self.assertEqual({k.arg:ast.literal_eval(k.value) for k in cli[0].keywords}['nargs'],2)
        fn=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_approved_premiere_copy_capture_preflight']
        owners=[n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='allow_premiere_copy_capture']
        self.assertEqual(len(fn),1);self.assertEqual(len(owners),1);self.assertIn(fn[0],owners[0].body)
        self.assertEqual([x.arg for x in fn[0].args.args],['approval_id'])
        self.assertIn('Explicit operator approval required',ast.unparse(owners[0]))
        # Branch must occur before the ordinary shared server creation and
        # all ordinary decorators, and return immediately after its sole tool.
        factory=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and owners[0] in n.body)
        branch=owners[0]
        self.assertIsInstance(branch.body[-1],ast.Return)
        self.assertEqual(ast.unparse(branch.body[-1].value),'server')
        ordinary=next(n for n in factory.body if isinstance(n,ast.FunctionDef) and n.name=='list_projects')
        self.assertLess(factory.body.index(branch),factory.body.index(ordinary))
        shared=[n for n in factory.body if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='server']
        self.assertEqual(len(shared),1);self.assertLess(factory.body.index(branch),factory.body.index(shared[0]))
        self.assertEqual([n.name for n in ast.walk(branch) if isinstance(n,ast.FunctionDef)],['get_approved_premiere_copy_capture_preflight'])
        self.assertIn("('--approve-premiere-copy-capture',('get_approved_premiere_copy_capture_preflight',),'read_only',True,False,",(ROOT/'mcp_capability_report.py').read_text())
        self.assertIn("UNLINKED=frozenset(('XCH-15','PST-04'))",(ROOT/'mcp_feature_routing.py').read_text())
    def test_isolated_branch_registers_only_exact_pair_with_fake_server(self):
        # Execute only the branch source under synthetic recorder classes.
        # No real SDK import, server startup or external calls.
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        branch=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='allow_premiere_copy_capture')
        f=ast.parse('def selected(store,allow_premiere_copy_capture=True):\n    pass\n').body[0]
        f.body=[branch]
        unit=ast.Module(body=[ast.parse('from __future__ import annotations').body[0],f],type_ignores=[])
        def annotations(**kw):return kw
        class FakeServer:
            def __init__(self,name,instructions):
                self.name=name;self.instructions=instructions;self.tools={}
            def tool(self,annotations):
                def register(fn):
                    self.tools[fn.__name__]=(fn,annotations);return fn
                return register
        class FakeToolError(Exception):pass
        ns={'ScopedToolServer':FakeServer,'ToolAnnotations':annotations,'ReadFault':ReadFault,'ToolError':FakeToolError}
        exec(compile(ast.fix_missing_locations(unit),'<synthetic-branch>','exec'),ns)
        with self.assertRaisesRegex(TypeError,'Explicit operator approval'):ns['selected'](object())
        approved=object.__new__(m.ApprovedPremiereCopyCaptureStore)
        result=m.check_pair(pack())
        with patch.object(m.ApprovedPremiereCopyCaptureStore,'get_approved_premiere_copy_capture_preflight',return_value=result) as get:
            server=ns['selected'](approved)
            self.assertEqual(set(server.tools),{'get_approved_premiere_copy_capture_preflight'})
            self.assertIn('No ordinary projects',server.instructions)
            fn,flags=server.tools['get_approved_premiere_copy_capture_preflight']
            self.assertEqual(flags,{'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False})
            self.assertEqual(fn(TOKEN),result);get.assert_called_once_with(TOKEN)
        with patch.object(m.ApprovedPremiereCopyCaptureStore,'get_approved_premiere_copy_capture_preflight',side_effect=ReadFault('PREMIERE_COPY_CAPTURE_NOT_APPROVED')):
            with self.assertRaisesRegex(FakeToolError,'NOT_APPROVED'):ns['selected'](approved).tools['get_approved_premiere_copy_capture_preflight'][0]('a'*32)
if __name__=='__main__':unittest.main()
