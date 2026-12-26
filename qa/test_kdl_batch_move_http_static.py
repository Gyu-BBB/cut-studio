"""Pure fixed graph, source and closed-proof checks; no runtime/HTTP/media."""
import ast,hashlib,json,struct,tempfile,unittest,zlib
from pathlib import Path
from qa import kdl_batch_move_http_bootstrap as bootstrap
from qa import guarded_kdl_batch_move_http as guard
from qa import kdl_batch_move_http_fixture as w

class Static(unittest.TestCase):
    def test_independent_graph_and_exact_planner_source(self):
        p=w.project(w.TARGET,('1'*32,'2'*32,'3'*32))
        w.verify_graph(p,p,False)
        moved=w.apply_plan(p,w.expected_plan())
        w.verify_graph(moved,p,True)
        self.assertEqual([round(c['start']*30) for c in p['clips']],[2,2,10,24])
        self.assertEqual([round(c['start']*30) for c in moved['clips']],[8,8,16,24])
        self.assertEqual(len(w.bad_plans(p)),12)
        changed=json.loads(json.dumps(moved));changed['clips'][2]['duration']=7/30
        with self.assertRaises(AssertionError):w.verify_graph(changed,p,True)
        wrong=w.expected_plan();wrong['changes'][1]['start']=9/30
        with self.assertRaises(AssertionError):w.apply_plan(p,wrong)
        self.assertEqual(w.sha((bootstrap.ROOT/'static/clip-batch-move.js').read_bytes()),w.PLANNER_PIN)
        self.assertIn('module.exports.plan(a)',w.NODE_CODE);self.assertIn(w.PLANNER_PIN,w.NODE_CODE)
    def test_fixed_synthetic_sources_and_pixel_oracle(self):
        for rgb in ((0,220,0),(0,0,220)):
            png=w.png_body(rgb);self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
            n,=struct.unpack('>I',png[33:37]);self.assertEqual(png[37:41],b'IDAT')
            self.assertEqual(zlib.decompress(png[41:41+n]),(b'\0'+bytes((*rgb,255))*16)*16)
        for i,pixel in enumerate(((0,0,0,0),(240,0,0,255),(0,220,0,255))):
            raw=bytes(pixel)*16;w.pixel_oracle(raw,i)
            with self.assertRaises(AssertionError):w.pixel_oracle(raw,(i+1)%3)
            with self.assertRaises(AssertionError):w.pixel_oracle(raw[:-4],i)
        cmd=w.video_command(Path('/private/tmp/fixed-batch-video.mp4'))
        self.assertEqual(cmd[cmd.index('-t')+1],'0.8');self.assertIn('anullsrc=r=48000:cl=stereo',cmd)
        self.assertIn('-n',cmd);self.assertNotIn('-y',cmd)
    def test_closed_evidence_source_and_parent_only_revparse(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"uiApplyUndoRedoVerified": false','"uiApplyUndoRedoVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(log.replace('"audioOutputVerified": false','"audioOutputVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/kdl_batch_move_http_source_pins.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for n,h in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/n).read_bytes()).hexdigest(),h,n)
        self.assertEqual(bootstrap.RUNTIME[w.NODE],('/opt/homebrew/Cellar/node/23.11.0/bin/node','01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'))
        tree=ast.parse((bootstrap.ROOT/'qa/kdl_batch_move_http_bootstrap.py').read_text())
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='git_head']
        self.assertEqual(len(calls),1)
        source=(bootstrap.ROOT/'qa/kdl_batch_move_http_bootstrap.py').read_text()
        self.assertIn("if parent:need(git_head()==head)",source)
        self.assertNotIn("git('status'",source);self.assertNotIn("git('show'",source)
        self.assertNotIn("git('ls-files'",source)
        inv=(bootstrap.ROOT/'qa/kdl_batch_move_http_tracked_inventory.json').read_bytes()
        self.assertEqual(hashlib.sha256(inv).hexdigest(),bootstrap.INVENTORY)
        names=json.loads(inv);self.assertEqual(set(pins),set(names)-bootstrap.DEMO_MEDIA-{
            'qa/kdl_batch_move_http_bootstrap.py','qa/kdl_batch_move_http_source_pins.json','qa/kdl_batch_move_http_tracked_inventory.json'})
        self.assertEqual(len(pins),bootstrap.PIN_COUNT)
        self.assertEqual(len(bootstrap.DEMO_MEDIA),5)
        self.assertEqual(names,sorted(set(names)))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'.git').write_bytes(b'synthetic');(root/'native').mkdir();(root/'native/f.cjs').write_bytes(b'fixed')
            bootstrap.inventory_gate(root,['native/f.cjs'])
            for item in ('extra','extra.json'):
                (root/item).write_bytes(b'x')
                with self.assertRaises(ValueError):bootstrap.inventory_gate(root,['native/f.cjs'])
                (root/item).unlink()
            (root/'extra-dir').mkdir()
            with self.assertRaises(ValueError):bootstrap.inventory_gate(root,['native/f.cjs'])
            (root/'extra-dir').rmdir()
            (root/'native/f.cjs').unlink();(root/'native/f.cjs').symlink_to(root/'.git')
            with self.assertRaises(ValueError):bootstrap.inventory_gate(root,['native/f.cjs'])
            (root/'native/f.cjs').unlink();(root/'native/f.cjs').write_bytes(b'fixed')
            (root/'native/f.cjs').chmod(0o666)
            with self.assertRaises(ValueError):bootstrap.inventory_gate(root,['native/f.cjs'])
        body=(bootstrap.ROOT/'qa/kdl_batch_move_http_fixture.py').read_text()
        self.assertIn("'browserVerified':False",body);self.assertIn("'uiApplyUndoRedoVerified':False",body)
        self.assertIn("'audioOutputVerified':False",body);self.assertIn("port not in (8768,18768)",body)

if __name__=='__main__':unittest.main()
