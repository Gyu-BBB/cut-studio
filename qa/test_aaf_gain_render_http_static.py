"""Pure source/data verification only; no HTTP, media process or worker."""
import hashlib,json,io,math,struct,unittest,wave
from pathlib import Path
from qa import aaf_gain_render_http_fixture as f
from qa import guarded_aaf_gain_render_http as g
from qa import aaf_gain_render_http_bootstrap as b

class Fixed(unittest.TestCase):
    def test_source_and_oracle(self):
        out=[]
        for i,extent in enumerate(f.COUNTS):
            raw=f.source_bytes(i)
            with wave.open(io.BytesIO(raw),'rb') as w:
                self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes()),(1,2,48000,extent))
                self.assertEqual(w.readframes(extent),struct.pack('<'+'h'*extent,*(f.source_sample(i,n) for n in range(extent))))
        for i in range(2):
            v=f.oracle(i)
            self.assertEqual(len(v),49920);self.assertEqual(v[:6*1920],[0.0]*(6*1920))
            raw=b''.join(round(x).to_bytes(3,'little',signed=True)*2 for x in v)
            f.pcm_oracle(raw,i);out.append(raw)
            bad=bytearray(raw);bad[0]=1
            with self.assertRaises(AssertionError):f.pcm_oracle(bytes(bad),i)
            bad=bytearray(raw);j=10*1920*6;bad[j]^=64;bad[j+3]^=64
            with self.assertRaises(AssertionError):f.pcm_oracle(bytes(bad),i)
        self.assertNotEqual(*out)

    def test_declared_graph_and_gain_plan(self):
        import aaf_export
        ids=('e'*32,'f'*32)
        for i,(rows,gains) in enumerate(((f.ROWS,f.GAINS),(f.EDITED,f.EDITED_GAINS))):
            request=f.project(i,ids)
            actual={**request,'assets':[{'id':aid,'type':'audio','aafMonoSource':True,'hasAudio':True,'aafPcmSource':{'samples':f.COUNTS[j]}} for j,aid in enumerate(ids)]}
            f.inspect_project(actual,i,ids)
            plan=aaf_export.ready(request,lambda _:actual,audio_only=True,audio_only_gain=True)
            self.assertEqual(plan,{'fps':25,'audioOnly':True,'audioOnlyGain':True,'compositionStartFrame':513,'tracks':{'audio':{'sourceTotals':list(f.COUNTS),'cuts':[[a*1920,s*1920,d*1920,j]+([gain] if gain is not None else []) for (a,s,d,j),gain in zip(rows,gains,strict=True)]}}})
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(request,lambda _:actual,audio_only=True)

    def test_closed_manifest(self):
        evidence='\n'.join(g.PREFIX+s for s in g.STAGES)+'\n'+g.PROOF+json.dumps(g.EXPECTED)
        self.assertEqual(g.diagnostic(evidence)['proof'],g.EXPECTED)
        self.assertIsNone(g.diagnostic(evidence.replace('"typedAafExecutedInThisWitness": false','"typedAafExecutedInThisWitness": true'))['proof'])
        self.assertIsNone(g.diagnostic(evidence.replace('"oracleMaxLsbBound": 3','"oracleMaxLsbBound": 4'))['proof'])
        raw=(b.ROOT/'qa/aaf_gain_render_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        for name,digest in json.loads(raw).items():self.assertEqual(hashlib.sha256((b.ROOT/name).read_bytes()).hexdigest(),digest)
        with self.assertRaises(ValueError):g.exact_pins()
if __name__=='__main__':unittest.main()
