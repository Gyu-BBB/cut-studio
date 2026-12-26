"""Pure source/bootstrap/oracle checks only; no media, subprocess or sockets."""
import ast,base64,copy,hashlib,json,tempfile,unittest,importlib.util
from pathlib import Path
from qa import mlt_elementary_http_bootstrap as b
from qa import guarded_mlt_elementary_http as guard
from qa import mlt_elementary_http_fixture as witness
from qa.test_mlt_elementary_import import fixture,refs,stream,packets,payload,enc
import mlt_elementary_import as product
import mlt_elementary_export as writer

class Held(unittest.TestCase):
    def test_independent_oracle_and_exact_timeline(self):
        for i,(w,h,fps,dn,dd) in enumerate(witness.CASES):
            aid='chosen-A' if i==0 else 'chosen-B';p=Path('/not-read')/(aid+Path(witness.SOURCE_NAMES[i]).suffix)
            records={aid:({'id':aid,'type':'video','hasAudio':False,'name':p.name,'duration':4/fps,'width':w,'height':h},p)}
            step=60000//fps
            def probe(path):
                self.assertEqual(path,p)
                return {'streams':[{'codec_type':'video','codec_name':'h264','width':w,'height':h,'sample_aspect_ratio':'1:1','field_order':'progressive',
                    'avg_frame_rate':f'{fps}/1','r_frame_rate':f'{fps}/1','nb_frames':'4','start_pts':0,'duration_ts':4*step,'time_base':'1/60000'}]}
            def packet(path):
                self.assertEqual(path,p);return b''.join(f'{j*step},{step}\n'.encode() for j in range(4))
            def validate(raw):
                from server import validate as native
                return native(raw,isolated_assets=records)
            raw=witness.authored_xml(i)
            def request(raw):
                return {'profile':witness.FORM,'projectBase64':base64.b64encode(raw).decode(),'projectSha256':witness.sha(raw),'mapping':[{'sourceOrdinal':1,'assetId':aid}],'assetIds':[aid],'acknowledged':True}
            r=product.preview(enc(request(raw)),records.__getitem__,probe,packet,validate)
            project=r['project'];self.assertEqual(witness.exact_project(project,aid,i),witness.ROWS)
            req={'profile':witness.FORM,'project':project,'mapping':[{'assetId':aid,'resource':witness.LABELS[i]}],'acknowledged':True}
            result=writer.export(enc(req),records.__getitem__,probe,packet);raw=witness.inspect_export(result,aid,i)
            for broken in (raw.replace(b'out="1"',b'out="2"'),raw.replace(witness.LABELS[i].encode(),b'private.mp4'),raw.replace(b'length="1"',b'length="2"',1)):
                with self.assertRaises(AssertionError):witness.inspect_export(result|{'xml':broken.decode(),'projectSha256':witness.sha(broken)},aid,i)
            for flag in ('hostVerified','projectSaved','originalPathsUsed'):
                with self.assertRaises(AssertionError):witness.inspect_export(result|{flag:True},aid,i)
            report=product.preview(enc(request(raw)),records.__getitem__,probe,packet,validate)
            self.assertEqual(witness.exact_project(report['project'],aid,i),witness.ROWS)
            self.assertEqual(witness.exact_project(validate(report['project']),aid,i),witness.ROWS)
            with self.assertRaises(ValueError):product.preview(enc(request(raw)|{'profile':witness.OLD}),records.__getitem__,probe,packet,validate)
            with self.assertRaises(ValueError):writer.export(enc(req|{'profile':witness.OLD}),records.__getitem__,probe,packet)
    def test_independent_source_frame_oracle_and_fixed_command(self):
        for i,n in enumerate(witness.COUNTS):
            raw=witness.authored_gray(i);self.assertEqual(len(raw),n*256);witness.verify_decoded(raw,i)
            # Count and every frame's independently known value are required.
            with self.assertRaises(AssertionError):witness.verify_decoded(raw[:-256],i)
            bad=bytearray(raw);bad[256]^=16
            with self.assertRaises(AssertionError):witness.verify_decoded(bytes(bad),i)
            cmd=witness.encode_command(Path('/not-read')/f'source-{i}.gray',Path('/not-read')/witness.SOURCE_NAMES[i],i)
            self.assertEqual(cmd[0],witness.FF);self.assertIn('-an',cmd);self.assertEqual(cmd[cmd.index('-frames:v')+1],str(n));self.assertEqual(cmd[cmd.index('-threads')+1],'1');self.assertEqual(cmd[cmd.index('-filter_threads')+1],'1');self.assertEqual(cmd[cmd.index('-video_track_timescale')+1],'60000');self.assertEqual(cmd[cmd.index('-framerate')+1],str(witness.CASES[i][2]));self.assertIn('setsar=1',cmd[cmd.index('-vf')+1]);self.assertIn('-n',cmd)
        with self.assertRaises(AssertionError):witness.encode_command(Path('/not-read/source-0.gray'),Path('/other/source-a.mp4'),0)
    def test_closed_evidence_and_pins(self):
        stages='\n'.join(guard.PREFIX+n for n in guard.STAGES);proof=stages+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(proof)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(proof.replace('"hostVerified": false','"hostVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        self.assertFalse(guard.diagnostic(proof+'\n'+guard.PREFIX+'private')['stageSequenceValid'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(b.ROOT/'qa/mlt_elementary_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((b.ROOT/name).read_bytes()).hexdigest(),pin,name)
        f=b.RepoFinder({'qa/seatbelt_loopback_child.py':b'v=12','qa/example.py':b'value=73'});spec=f.find_spec('qa.example');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);self.assertEqual(m.value,73)
        with self.assertRaises(ModuleNotFoundError):f.find_spec('qa.unapproved')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'good.py').write_bytes(b'pass');b.reject_caches(root,{'good.py'})
            for name in ('bad.py','good.pyc','shadow.so','shadow.dylib'):
                path=root/name;path.write_bytes(b'bad')
                with self.assertRaises(ValueError):b.reject_caches(root,{'good.py'})
                path.unlink()
        tree=ast.parse((b.ROOT/'qa/guarded_mlt_elementary_http.py').read_text());self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        src=(b.ROOT/'qa/mlt_elementary_http_fixture.py').read_text();self.assertNotIn('sys.path.insert',src);self.assertIn('port not in (8768,18768)',src);self.assertIn("'-I','-S','-B','-c'",src);self.assertIn("'applicationRenderVerified':False",src)
if __name__=='__main__':unittest.main()
