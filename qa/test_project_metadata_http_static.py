"""Prepared pure closure and independent-oracle checks; no execution this turn."""
import ast,hashlib,json,tempfile,unittest
from pathlib import Path
from qa import project_metadata_http_bootstrap as b
from qa import guarded_project_metadata_http as g
from qa import project_metadata_http_fixture as w

class Fixed(unittest.TestCase):
    def test_frozen_namespace(self):
        root=b.ROOT;raw=(root/'qa/project_metadata_http_source_pins.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        pins=json.loads(raw)
        inv=(root/'qa/project_metadata_http_tracked_inventory.json').read_bytes();self.assertEqual(hashlib.sha256(inv).hexdigest(),b.INVENTORY)
        names=json.loads(inv)
        demo={'examples/demo/01-orbit.mp4','examples/demo/02-lanes.mp4','examples/demo/03-export.mp4','examples/demo/04-title.png','examples/demo/05-score.wav'}
        self.assertEqual({n for n in names if Path(n).suffix.lower() in ('.wav','.mp4','.png')},demo)
        self.assertEqual(set(pins),set(names)-demo-{'qa/project_metadata_http_bootstrap.py','qa/project_metadata_http_source_pins.json','qa/project_metadata_http_tracked_inventory.json'})
        self.assertEqual(len(pins),b.PIN_COUNT)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),pin,name)
        self.assertEqual(pins['qa/guarded_hidden_psd_browser.py'],'5100cf3be298bdcf070eaed73aca22047e2b40ec84f3086005c10277b3b4bba2')
        self.assertEqual(pins['qa/seatbelt_loopback_child.py'],'6143e8a64b24a30d89508a1828d595c935b78ce1f8e3c692df07fa04be7486fb')
        self.assertEqual(pins['chunk_export_resource_guard.py'],'36845375706362c7edacd801d1fc190ab17c0d01dacf4e3fefb9b671279d047f')
        tree=ast.parse((root/'qa/project_metadata_http_bootstrap.py').read_text())
        method=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='git_head')
        body=ast.unparse(method);self.assertIn("'rev-parse', 'HEAD'",body)
        for word in ("'status'","'show'","'ls-files'","'diff'"):self.assertNotIn(word,body)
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
    def test_independent_tags_and_color_oracle(self):
        for format_,codecs in (('mp4',('h264','aac')),('prores422',('prores','pcm_s24le'))):
            streams=[{'codec_type':'video','codec_name':codecs[0],'width':720,'height':720,'avg_frame_rate':'24/1','nb_read_frames':'2'},
                     {'codec_type':'audio','codec_name':codecs[1],'sample_rate':'48000','channels':2}]
            encode=lambda tags:json.dumps({'streams':streams,'format':{'tags':tags}},ensure_ascii=False).encode()
            w.independent_tags_and_streams(encode(w.TAGS),format_,True)
            w.independent_tags_and_streams(encode({'encoder':'fixture'}),format_,False)
            with self.assertRaises(AssertionError):w.independent_tags_and_streams(encode({**w.TAGS,'author':'wrong'}),format_,True)
            with self.assertRaises(AssertionError):w.independent_tags_and_streams(encode(w.TAGS),format_,False)
            streams[0]['nb_read_frames']='1'
            with self.assertRaises(AssertionError):w.independent_tags_and_streams(encode(w.TAGS),format_,True)
        raw=bytearray(w.W*w.H*3);offset=(360*w.W+320)*3;raw[offset:offset+40*3]=bytes((224,48,16))*40
        w.color_oracle(bytes(raw))
        with self.assertRaises(AssertionError):w.color_oracle(bytes(raw[:-3]))
        raw[:3]=bytes((224,48,16))
        with self.assertRaises(AssertionError):w.color_oracle(bytes(raw))
    def test_closed_receipt_and_fixed_graph(self):
        log='\n'.join(g.PREFIX+n for n in g.STAGES)+'\n'+g.PROOF+json.dumps(g.EXPECTED)
        self.assertEqual(g.diagnostic(log)['proof'],g.EXPECTED)
        self.assertIsNone(g.diagnostic(log.replace('"loudnessRemuxVerified": false','"loudnessRemuxVerified": true'))['proof'])
        self.assertIsNone(g.diagnostic(g.PROOF+json.dumps(g.EXPECTED))['proof'])
        with self.assertRaises(ValueError):g.exact_pins()
        self.assertEqual(w.project(w.OPT_IN)['projectMetadata'],w.VALUES)
        self.assertEqual(w.project(w.OPT_OUT)['projectMetadata'],{**w.VALUES,'includeInExport':False})
        self.assertNotIn('projectMetadata',w.project(w.LEGACY))
if __name__=='__main__':unittest.main()
