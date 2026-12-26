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
        records=refs();records['chosen-B']=(records['chosen-B'][0],records['chosen-B'][1].with_suffix('.mov'))
        read=records.__getitem__;by_path={p:witness.COUNTS[i] for i,(_,p) in enumerate(records.values())}
        def validate(raw):
            from server import validate as native
            return native(raw,isolated_assets=records)
        ids=('chosen-A','chosen-B');p=validate(witness.authored_project(ids));self.assertEqual(witness.exact_project(p,ids),witness.ROWS)
        req={'profile':product.PROFILE,'project':p,'mapping':[{'assetId':aid,'resource':witness.LABELS[i]} for i,aid in enumerate(ids)],'acknowledged':True}
        probe=lambda path:stream(by_path[path]);packet=lambda path:packets(by_path[path])
        result=writer.export(enc(req),read,probe,packet)
        raw=witness.inspect_export(result,ids)
        for broken in (raw.replace(b'out="5"',b'out="6"'),raw.replace(b'handoff-a.mp4',b'private.mp4'),raw.replace(b'length="3"',b'length="4"',1)):
            changed=result|{'xml':broken.decode(),'projectSha256':witness.sha(broken)}
            with self.assertRaises(AssertionError):witness.inspect_export(changed,ids)
        for flag in ('hostVerified','projectSaved','originalPathsUsed'):
            with self.assertRaises(AssertionError):witness.inspect_export(result|{flag:True},ids)
        report=product.preview(enc(payload(raw,True)),read,probe,packet,validate)
        self.assertEqual(witness.exact_project(report['project'],ids),witness.ROWS)
        self.assertEqual(witness.exact_project(validate(report['project']),ids),witness.ROWS)
    def test_independent_source_frame_oracle_and_fixed_command(self):
        for i,n in enumerate(witness.COUNTS):
            raw=witness.authored_gray(i);self.assertEqual(len(raw),n*256);witness.verify_decoded(raw,i)
            # Count and every frame's independently known value are required.
            with self.assertRaises(AssertionError):witness.verify_decoded(raw[:-256],i)
            bad=bytearray(raw);bad[256]^=16
            with self.assertRaises(AssertionError):witness.verify_decoded(bytes(bad),i)
            cmd=witness.encode_command(Path('/not-read')/f'source-{i}.gray',Path('/not-read')/witness.SOURCE_NAMES[i],i)
            self.assertEqual(cmd[0],witness.FF);self.assertIn('-an',cmd);self.assertEqual(cmd[cmd.index('-frames:v')+1],str(n));self.assertEqual(cmd[cmd.index('-threads')+1],'1');self.assertEqual(cmd[cmd.index('-filter_threads')+1],'1');self.assertEqual(cmd[cmd.index('-video_track_timescale')+1],'30000');self.assertIn('-n',cmd)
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
