"""Pure source and fixture assertions only; no media tools, sockets, or host."""
import copy,hashlib,json,struct,unittest,ast
from pathlib import Path
from qa import pst03_keys_http_bootstrap as bootstrap
from qa import guarded_pst03_keys_http as guard
from qa import pst03_keys_http_fixture as fixture

class Static(unittest.TestCase):
    def test_actual_generated_bytes_and_native_data_only(self):
        import visual_presets,server
        raw=(fixture.ROOT/'qa/pst03_keys_native_preset.json').read_bytes();p=fixture.check_preset(raw)
        summary=visual_presets.check_summary(p,server.normalize_effects)
        self.assertEqual(summary,{'name':'Operator opacity keys draft','release':None,'effects':0,'motion':0,'transform':3,'lut':False,'lutDigest':None})
        patch=visual_presets.apply_preset(p,Path('/not-opened-synthetic'),server.normalize_effects);fixture.verify_patch(p,patch)
        asset='c'*32;registered={'id':asset,'type':'image','name':fixture.SOURCE_NAME,'width':fixture.W,'height':fixture.H,'hasAudio':False,'url':'/media/'+asset,'duration':0}
        inputs={asset:(registered,Path('/not-opened-synthetic/fixed-opacity.png'))}
        prior=server.validate(fixture.authored(asset),isolated_assets=inputs)
        self.assertEqual(prior['clips'][0]['transformKeys']['rotation'][1]['v'],10)
        project=copy.deepcopy(prior);project['id']=fixture.TARGET;project['name']='Fixed opacity target';project['clips'][0].update(patch)
        new=server.validate(project,isolated_assets=inputs);fixture.verify_project(new,asset,fixture.TARGET)
        self.assertEqual(server.validate(new,isolated_assets=inputs),new)
        for name in ('duplicate','ease','position'):
            invalid=copy.deepcopy(p);ks=invalid['settings']['transformKeys']['opacity']
            if name=='duplicate':ks[1]['t']=0
            elif name=='ease':ks[1]['ease']='AdobeUnsupported'
            else:ks[1]['t']=1.1
            with self.assertRaises(ValueError):visual_presets.check_summary(invalid,server.normalize_effects)
            with self.assertRaises(ValueError):visual_presets.apply_preset(invalid,Path('/not-opened-synthetic'),server.normalize_effects)
    def test_exact_alpha_oracle_and_fixed_decoder(self):
        png=fixture.source_png();self.assertLess(len(png),fixture.CAP);self.assertEqual(struct.unpack_from('>IIBBBBB',png,16),(1280,720,8,6,0,0,0))
        self.assertEqual([fixture.alpha_expected(n) for n in range(6)],[0,85,170,255,170,85])
        for n in range(6):
            a=fixture.alpha_expected(n);raw=bytes((200,100,40,a))*16;fixture.verify_samples(raw,n)
            if a<254:
                bad=bytearray(raw);bad[3]=a+2
                with self.assertRaises(AssertionError):fixture.verify_samples(bytes(bad),n)
            with self.assertRaises(AssertionError):fixture.verify_samples(raw[:-4],n)
        cmd=fixture.sample_command();self.assertEqual(cmd[0],fixture.FF);self.assertEqual(cmd[cmd.index('-protocol_whitelist')+1],'pipe');self.assertEqual(cmd[cmd.index('-i')+1],'pipe:0');self.assertEqual(cmd[-1],'pipe:1');self.assertEqual(cmd[cmd.index('-threads')+1],'1')
    def test_closed_evidence_and_exact_source_manifest(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"automaticAdobeMappingVerified": false','"automaticAdobeMappingVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/pst03_keys_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/name).read_bytes()).hexdigest(),pin,name)
        self.assertEqual(pins['qa/pst03_keys_native_preset.json'],fixture.PRESET_PIN)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_pst03_keys_http.py').read_text());self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        source=(bootstrap.ROOT/'qa/pst03_keys_http_fixture.py').read_text();self.assertIn('port not in (8768,18768)',source);self.assertIn("'-I','-S','-B','-c'",source);self.assertIn("'automaticAdobeMappingVerified':False",source)

if __name__=='__main__':unittest.main()
