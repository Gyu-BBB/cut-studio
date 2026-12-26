"""Pure independent fixture/data/source proof preparation only."""
import ast,hashlib,json,unittest
from pathlib import Path
from qa import fcpxml_opacity_http_bootstrap as bootstrap
from qa import guarded_fcpxml_opacity_http as guard
from qa import fcpxml_opacity_http_fixture as fixture

class Static(unittest.TestCase):
    def test_independent_authored_wire_and_native_data_roundtrip(self):
        import fcpxml_opacity as product,server
        ids=('c'*32,'d'*32)
        sources={aid:({'id':aid,'name':fixture.SOURCE_NAMES[i],'type':'video','width':fixture.W,'height':fixture.H,
                     'hasAudio':False,'url':'/media/'+aid,'duration':fixture.COUNTS[i]/fixture.FPS},
                     Path('/not-opened-synthetic')/(aid+Path(fixture.SOURCE_NAMES[i]).suffix)) for i,aid in enumerate(ids)}
        by_path={path:a for a,path in sources.values()}
        def validate(p):return server.validate(p,isolated_assets=sources)
        def probe(path):
            a=by_path[path];n=round(a['duration']*fixture.FPS)
            return {'streams':[{'codec_type':'video','width':fixture.W,'height':fixture.H,'avg_frame_rate':'25/1','r_frame_rate':'25/1',
                'field_order':'progressive','sample_aspect_ratio':'1:1','time_base':'1/25000','duration_ts':1000*n,
                'duration':str(a['duration']),'start_time':'0'}],'format':{'start_time':'0'}}
        xml=fixture.authored_xml();fixture.verify_wire(xml,None,authored=True)
        req={'profile':fixture.PROFILE,'xml':xml,'assetIds':list(ids)}
        p=product.import_project(req,sources.__getitem__,validate)['project'];fixture.verify_project(p,ids)
        r=product.export({'profile':fixture.PROFILE,'project':p},sources.__getitem__,probe,validate)
        fixture.verify_wire(r['xml'],[sources[i][1] for i in ids])
        q=product.import_project(req|{'xml':r['xml']},sources.__getitem__,validate)['project'];fixture.verify_project(q,ids)
        for x in (xml.replace('mode="0"','mode="4"',1),xml.replace('amount="0.375"','amount="0.3751"'),xml.replace('duration="18/25s"','duration="17/25s"')):
            with self.assertRaises(ValueError):product.import_project(req|{'xml':x},sources.__getitem__,validate)
    def test_independent_media_fixture_and_exact_commands(self):
        for i in (0,1):
            raw=fixture.authored_gray(i);fixture.verify_decoded(raw,i)
            self.assertEqual(len(raw),fixture.COUNTS[i]*256)
            cmd=fixture.encode_command(Path('/synthetic/source-'+str(i)+'.gray'),Path('/synthetic')/fixture.SOURCE_NAMES[i],i)
            self.assertEqual(cmd[0],fixture.FF);self.assertIn('scale=1280:720:flags=neighbor,setsar=1',cmd)
            self.assertEqual(cmd[cmd.index('-framerate')+1],'25');self.assertEqual(cmd[cmd.index('-threads')+1],'1');self.assertIn('-an',cmd)
    def test_closed_evidence_and_exact_source_manifest(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"adobeHostVerified": false','"adobeHostVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/fcpxml_opacity_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1200)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/name).read_bytes()).hexdigest(),pin,name)
        source=(bootstrap.ROOT/'fcpxml_opacity.py').read_text()
        self.assertIn("f'/dev/fd/{fd}'",source);self.assertIn('pass_fds=(fd,)',source)
        self.assertIn("'-enable_drefs','0','-use_absolute_path','0'",source)
        self.assertIn("'-show_streams','-show_format'",source)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_fcpxml_opacity_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))

if __name__=='__main__':unittest.main()
