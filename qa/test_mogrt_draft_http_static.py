"""Pure fixture/closed evidence/source hashes; no Node, media, HTTP or browser."""
import ast,hashlib,json,unittest
from pathlib import Path
from qa import mogrt_draft_http_bootstrap as b
from qa import guarded_mogrt_draft_http as guard
from qa import mogrt_draft_http_fixture as w

class Static(unittest.TestCase):
    def test_independent_control_and_native_graph(self):
        from mogrt_inspect import inspect
        import server
        body=w.declaration_archive();report=inspect(body)
        self.assertEqual(report['mode'],'metadata-only')
        controls=report['controls'];self.assertEqual([(i,c['value']) for i,c in enumerate(controls) if c['kind']=='text'],[(0,'Original A'),(2,'Original B')])
        baseline=server.validate(w.project(w.TARGET),isolated_assets={})
        args=w.plan_args(baseline,controls);self.assertEqual([x['index'] for x in args['drafts']],[2,0])
        self.assertEqual(len(w.bad_plans(args,server.validate(w.project(w.BLOCKED,True),isolated_assets={}))),10)
        self.assertEqual([r['text'] for r in w.expected_plan()['rows']],['A7 TITLE','B9'])
        saved=server.validate(w.append_plan(baseline,w.expected_plan()),isolated_assets={})
        w.exact_graph(saved,baseline);self.assertEqual(server.validate(saved,isolated_assets={}),saved)
        self.assertEqual(w.sha((b.ROOT/'static/mogrt-inspect.js').read_bytes()),w.PLANNER_PIN)
        self.assertIn('module.exports.draftPlan',w.NODE_CODE);self.assertIn(w.PLANNER_PIN,w.NODE_CODE)
    def test_pixel_oracle_mutations(self):
        for i,color in enumerate(((224,48,16,255),(16,64,224,255))):
            raw=bytearray(w.W*w.H*4);offset=(360*w.W+320)*4;raw[offset:offset+40*4]=bytes(color)*40
            w.pixel_oracle(bytes(raw),i)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw),1-i)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw[:-4]),i)
            raw[:4]=bytes(color)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw),i)
    def test_closed_stages_source_pins_runtime(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"originalMogrtRenderVerified": false','"originalMogrtRenderVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(b.ROOT/'qa/mogrt_draft_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for n,h in pins.items():self.assertEqual(hashlib.sha256((b.ROOT/n).read_bytes()).hexdigest(),h,n)
        self.assertEqual(b.RUNTIME[w.NODE],('/opt/homebrew/Cellar/node/23.11.0/bin/node','01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'))
        tree=ast.parse((b.ROOT/'qa/guarded_mogrt_draft_http.py').read_text());self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        body=(b.ROOT/'qa/mogrt_draft_http_fixture.py').read_text()
        for token in ("'originalMogrtRenderVerified':False","'glyphShapeParityVerified':False","'nativeOneFramePngOutputs':2","'uiApplyUndoRedoVerified':False","port not in (8768,18768)","'-I','-S','-B','-c'"):self.assertIn(token,body)
if __name__=='__main__':unittest.main()
