"""Pure source/data tests. No fixture, media tool, socket or native runtime."""
import hashlib,json,unittest,ast,gzip
from pathlib import Path
from qa import prproj_native_http_bootstrap as bootstrap
from qa import guarded_prproj_native_http as guard
from qa import prproj_native_http_fixture as fixture

class Static(unittest.TestCase):
    def test_independent_fixture_and_plans(self):
        import premiere_declared_clock_draft as draft,premiere_declared_clock_plan as plan
        for revision,raw in ((38,fixture.project_xml(38)),(45,gzip.compress(fixture.project_xml(45),mtime=0))):
            desc=draft.describe(draft.canonical(fixture.envelope(raw)));self.assertEqual(desc['projectRevision'],revision)
            self.assertFalse(desc['mediaOpened']);self.assertEqual(desc['cutCount'],3)
            p=plan.preview_request(draft.canonical(fixture.envelope(raw,fixture.PLAN)|{'sourceClocks':fixture.declarations()}))
            fixture.inspect_plan(p,revision)
        with self.assertRaises(ValueError):draft.describe(draft.canonical(fixture.envelope(fixture.project_xml(38,unsupported=True))))
        req=fixture.declarations();req[1]['frameCount']=13
        with self.assertRaises(ValueError):plan.plan(fixture.project_xml(38),req)
    def test_fixed_input_oracles_and_native_project(self):
        import server
        for i in (0,1):
            raw=fixture.authored_gray(i);fixture.verify_decoded(raw,i)
            self.assertEqual(len(raw),fixture.COUNTS[i]*256)
            cmd=fixture.encode_command(Path('/synthetic/source-'+str(i)+'.gray'),Path('/synthetic')/fixture.SOURCE_NAMES[i],i)
            self.assertEqual(cmd[0],fixture.FF);self.assertIn('scale=1280:720:flags=neighbor,setsar=1',cmd)
            self.assertEqual(cmd[cmd.index('-framerate')+1],'25');self.assertEqual(cmd[cmd.index('-threads')+1],'1');self.assertIn('-an',cmd)
        ids=('c'*32,'d'*32)
        assets={aid:({'id':aid,'name':'Fixed selected','type':'video','hasAudio':False,'width':fixture.W,'height':fixture.H,'duration':fixture.COUNTS[i]/fixture.FPS,'url':'/media/'+aid},Path('/not-opened-synthetic')/fixture.SOURCE_NAMES[i]) for i,aid in enumerate(ids)}
        clips=[dict(id=f'picture-{i}',trackId='v1',kind='video',assetId=ids[oid-1],start=a/fixture.FPS,sourceIn=c/fixture.FPS,duration=(b-a)/fixture.FPS,volume=0) for i,(oid,a,b,c,_) in enumerate(fixture.ROWS,1)]
        native=server.validate(dict(version=1,name='Fixed draft',width=fixture.W,height=fixture.H,fps=fixture.FPS,tracks=[{'id':'v1','type':'visual'}],assets=[{'id':aid} for aid in ids],clips=clips),isolated_assets=assets)
        fixture.inspect_project(native,ids)
        self.assertEqual(server.validate(native,isolated_assets=assets),native)
    def test_source_manifest_closed_evidence_and_fd_contract(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"originalAdobeSourceIdentityVerified": false','"originalAdobeSourceIdentityVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/prproj_native_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1200)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/name).read_bytes()).hexdigest(),pin,name)
        source=(bootstrap.ROOT/'premiere_declared_clock_draft.py').read_text()
        self.assertIn("f'/dev/fd/{fd}'",source);self.assertIn('pass_fds=(fd,)',source)
        self.assertIn("'-enable_drefs','0','-use_absolute_path','0'",source)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_prproj_native_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))

if __name__=='__main__':unittest.main()
