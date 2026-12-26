"""Pure manifest/closed evidence/oracle checks; no Node VM or HTTP/render."""
import ast,hashlib,json,tempfile,unittest
from pathlib import Path
from qa import render_queue_http_bootstrap as b
from qa import guarded_render_queue_http as g
from qa import render_queue_http_fixture as w
class Static(unittest.TestCase):
    def test_pins_and_parent_only_git(self):
        raw=(b.ROOT/'qa/render_queue_http_source_pins.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1200)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((b.ROOT/name).read_bytes()).hexdigest(),pin,name)
        self.assertEqual(pins['static/render-queue.js'],w.QUEUE_PIN)
        self.assertEqual(pins['qa/render_queue_http_node.cjs'],w.NODE_PIN)
        self.assertEqual(pins['qa/guarded_hidden_psd_browser.py'],'5100cf3be298bdcf070eaed73aca22047e2b40ec84f3086005c10277b3b4bba2')
        self.assertEqual(pins['qa/seatbelt_loopback_child.py'],'6143e8a64b24a30d89508a1828d595c935b78ce1f8e3c692df07fa04be7486fb')
        self.assertEqual(pins['chunk_export_resource_guard.py'],'36845375706362c7edacd801d1fc190ab17c0d01dacf4e3fefb9b671279d047f')
        inventory=(b.ROOT/'qa/render_queue_http_tracked_inventory.json').read_bytes()
        self.assertEqual(hashlib.sha256(inventory).hexdigest(),b.INVENTORY)
        names=json.loads(inventory)
        demo={'examples/demo/01-orbit.mp4','examples/demo/02-lanes.mp4','examples/demo/03-export.mp4','examples/demo/04-title.png','examples/demo/05-score.wav'}
        self.assertEqual({n for n in names if Path(n).suffix.lower() in ('.wav','.mp4','.png')},demo)
        self.assertEqual(set(pins),set(names)-demo-{'qa/render_queue_http_bootstrap.py','qa/render_queue_http_source_pins.json','qa/render_queue_http_tracked_inventory.json'})
        self.assertEqual(len(pins),b.PIN_COUNT)
        tree=ast.parse((b.ROOT/'qa/render_queue_http_bootstrap.py').read_text())
        method=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='git_head')
        method_text=ast.unparse(method)
        self.assertIn("'rev-parse', 'HEAD'",method_text)
        for word in ("'status'","'show'","'ls-files'","'diff'"):self.assertNotIn(word,method_text)
        bind=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='bind')
        calls=lambda n:[i for i in ast.walk(n) if isinstance(i,ast.Call) and isinstance(i.func,ast.Name) and i.func.id=='git_head']
        self.assertEqual(len(calls(bind)),1)
        self.assertEqual(sum(len(calls(n)) for n in bind.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='parent'),1)
        self.assertIn('os.O_NOFOLLOW',b.BOOTSTRAP_CODE)
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);(r/'.git').write_bytes(b'pointer');(r/'d').mkdir();(r/'d'/'f.py').write_bytes(b'pass')
            b.inventory_gate(r,['d/f.py'])
            (r/'extra').write_bytes(b'x')
            with self.assertRaises(ValueError):b.inventory_gate(r,['d/f.py'])
            (r/'extra').unlink();(r/'extra-dir').mkdir()
            with self.assertRaises(ValueError):b.inventory_gate(r,['d/f.py'])
            (r/'extra-dir').rmdir();(r/'d'/'f.py').unlink();(r/'d'/'f.py').symlink_to(r/'.git')
            with self.assertRaises(ValueError):b.inventory_gate(r,['d/f.py'])
        node=(b.ROOT/'qa/render_queue_http_node.cjs').read_text()
        self.assertIn(w.QUEUE_PIN,node);self.assertIn("hostname:'127.0.0.1'",node);self.assertIn("assert.equal(route,'/api/render-range')",node)
    def test_pixel_oracle(self):
        for i,color in enumerate(((224,48,16,255),(16,64,224,255))):
            raw=bytearray(w.W*w.H*4);offset=(360*w.W+320)*4;raw[offset:offset+40*4]=bytes(color)*40
            w.pixel_oracle(bytes(raw),i)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw),1-i)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw[:-4]),i)
            raw[:4]=bytes(color)
            with self.assertRaises(AssertionError):w.pixel_oracle(bytes(raw),i)
    def test_closed_receipt(self):
        log='\n'.join(g.PREFIX+n for n in g.STAGES)+'\n'+g.PROOF+json.dumps(g.EXPECTED)
        self.assertEqual(g.diagnostic(log)['proof'],g.EXPECTED)
        self.assertIsNone(g.diagnostic(log.replace('"actualCancelRaceVerified": false','"actualCancelRaceVerified": true'))['proof'])
        self.assertIsNone(g.diagnostic(g.PROOF+json.dumps(g.EXPECTED))['proof'])
        with self.assertRaises(ValueError):g.exact_pins()
        self.assertEqual(w.project()['clips'][0]['color'],'#e03010')
        self.assertEqual(w.project()['fps'],24)
if __name__=='__main__':unittest.main()
