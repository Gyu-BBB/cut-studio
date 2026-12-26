"""Pure fixed fixture/pin validation only; no media tools, sockets or tracker."""
import ast,hashlib,json,unittest
from pathlib import Path
from qa import msk05_cycle_http_bootstrap as bootstrap
from qa import guarded_msk05_cycle_http as guard
from qa import msk05_cycle_http_fixture as fixture

class Static(unittest.TestCase):
    def test_exact_predeclared_synthetic_source(self):
        from qa.test_mask_multipatch import texture,render
        raw=texture(314);clean=[render(raw,*p) for p in fixture.POSES];contrast=[render(raw,i,i) for i in range(fixture.N)]
        contrast[2]=bytes(round(128+(v-128)*.22) for v in contrast[2])
        for case,expected in [('clean',clean),('contrast',contrast)]:
            frames=fixture.author(case);self.assertEqual(frames,expected)
            self.assertEqual(len(frames),5);self.assertEqual(sum(map(len,frames)),5*128*96)
            fixture.verify_decode(b''.join(frames),frames)
            bad=bytearray(b''.join(frames));bad[0]^=4
            with self.assertRaises(AssertionError):fixture.verify_decode(bytes(bad),frames)
            with self.assertRaises(AssertionError):fixture.verify_decode(bytes(bad[:-1]),frames)
            cmd=fixture.encode_command(Path('/not-opened')/(case+'.mp4'),case)
            self.assertEqual(cmd[0],fixture.FF);self.assertEqual(cmd[cmd.index('-threads')+1],'1')
            self.assertEqual(cmd[cmd.index('-video_track_timescale')+1],'600');self.assertEqual(cmd[cmd.index('-frames:v')+1],'5')
            self.assertIn('-an',cmd);self.assertIn('-n',cmd)
    def test_closed_oracle_and_native_data_only_save(self):
        import server
        for case in fixture.CASES:
            keys={'keys':[],'similarity':[]}
            for i in range(fixture.N):
                dx,dy,a,s=fixture.pose(case,i);t=round(i/(fixture.FPS*fixture.D),8)
                keys['keys'].append({'t':t,'x':(fixture.CX+.5+dx)/fixture.W,'y':(fixture.CY+.5+dy)/fixture.H,'ease':'linear'})
                keys['similarity'].append({'t':t,'angle':a,'scale':s})
            fixture.verify_pose(keys,case)
            invalid={**keys,'keys':[dict(k) for k in keys['keys']]};invalid['keys'][2]['t']=.99
            with self.assertRaises(AssertionError):fixture.verify_pose(invalid,case)
        asset='c'*32;record={'id':asset,'type':'video','width':fixture.W,'height':fixture.H,'duration':5/6,'hasAudio':False,'name':'fixed.mp4','url':'/media/'+asset}
        inputs={asset:(record,Path('/not-opened/fixed.mp4'))}
        p=server.validate(fixture.project(asset,fixture.TARGET,keys),isolated_assets=inputs)
        checked={'keys':p['clips'][0]['maskKeys'],'similarity':p['clips'][0]['maskSimilarity']}
        fixture.verify_pose(checked,'contrast');fixture.verify_project(p,asset,checked)
        self.assertEqual(server.validate(p,isolated_assets=inputs),p)
    def test_closed_stages_and_source_pins(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"realCameraVerified": false','"realCameraVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/msk05_cycle_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for n,h in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/n).read_bytes()).hexdigest(),h,n)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_msk05_cycle_http.py').read_text());self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        body=(bootstrap.ROOT/'qa/msk05_cycle_http_fixture.py').read_text();self.assertIn('port not in (8768,18768)',body);self.assertIn("'-I','-S','-B','-c'",body)
        self.assertIn("'contrastCycleRefusedSample':2",body);self.assertIn("'realCameraVerified':False",body)

if __name__=='__main__':unittest.main()
