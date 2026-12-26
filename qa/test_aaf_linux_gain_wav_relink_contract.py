"""Pure in-memory exact PCM/metadata/guard contracts; no SDK or kernel calls."""
import hashlib,importlib.util,struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'qa'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
w=load('aaf_linux_gain_wav_relink_witness');s=load('aaf_linux_gain_wav_relink_stage');o=load('aaf_linux_typed_audio_only_gain_witness')
def sha(b):return hashlib.sha256(b).hexdigest()
class Contract(unittest.TestCase):
    def test_exact_prior_guard_stage_and_workflow(self):
        self.assertNotIn('aaf2',sys.modules);self.assertEqual(s.PRODUCT,w.PINS)
        for name,pin in s.PRODUCT.items():self.assertEqual(sha((ROOT/name).read_bytes()),pin)
        for name,pin in s.WITNESS_PINS.items():self.assertEqual(sha((ROOT/'qa'/name).read_bytes()),pin)
        self.assertEqual(s.WITNESS_PINS['aaf_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        self.assertEqual(s.WITNESS_PINS['aaf_linux_typed_audio_only_gain_witness.py'],'da1edc00eae178aeccd18dbf4e1c65f747de16ae44d375584e4c1e30561364fe')
        text=(ROOT/'qa/aaf_linux_gain_wav_relink_stage.py').read_text().replace('feature/aaf-audio-only-gain-wav-relink-214','feature/aaf-wav-relink-linux-proof-203').replace('cut-aaf-gain-wav-relink-214','cut-aaf-wav-relink-203')
        prior_product="PRODUCT={'aaf_export.py': '9dedb86015ffe035fd5ee3dc318642a3cf2ce78b2990741d28f8ad48e8c1d974', 'aaf_inspect.py': 'd3cd2b12e03cf09d88d065204d929e230089df5f97c663cef89afe6c383ca03f', 'aaf_gain.py': '005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3', 'aaf_stereo.py': 'd69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1', 'audio_copy_provenance.py': '5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078', 'aaf_relink.py': 'c111653e6bd458637885a5c85346b3d09348c4f099d48c4fac555045d38922ef', 'native_wav_clock.py': 'f329bccd0f448e0b12273cf386f4d7baca8d9fce14e0fc33d95c157ac6c6b81c'}"
        prior_witness="WITNESS_PINS={'aaf_linux_isolation.py': '6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0', 'aaf_linux_typed_audio_only_two_witness.py': '33198da2b7d7fca1898391868496025e53e6261d7ab13719a471e047af0d054e', 'aaf_linux_wav_relink_witness.py': '4d062588196a2a75f83f040be3a2bb548b2bd38c47c303c4b853be2a43052af3'}"
        text=text.replace(next(l for l in text.splitlines() if l.startswith('PRODUCT=')),prior_product).replace(next(l for l in text.splitlines() if l.startswith('WITNESS_PINS=')),prior_witness)
        self.assertEqual(sha(text.encode()),'de347dc496c3035673203b84e1501e56e52ecc45b2f7ea43c3fa633d9f4f89fd')
        old=(ROOT/'.github/workflows/aaf-linux-gain-wav-relink-214.yml').read_text().replace('gain WAV source relink','WAV source relink').replace('feature/aaf-audio-only-gain-wav-relink-214','feature/aaf-wav-relink-linux-proof-203').replace('cut-aaf-gain-wav-relink-214','cut-aaf-wav-relink-203').replace('qa/aaf_linux_gain_wav_relink_stage.py','qa/aaf_linux_wav_relink_stage.py').replace('/app/aaf_linux_gain_wav_relink_witness.py','/app/aaf_linux_wav_relink_witness.py')
        self.assertEqual(sha(old.encode()),'ea1f0213b643faaf68885d217b067e42469599ab434df5387f124ec7613c55c5')
        body=(ROOT/'qa/aaf_linux_gain_wav_relink_witness.py').read_text();self.assertLess(body.index('guards=confine()'),body.index('import aaf2,aaf_inspect'))
        self.assertIn("audio_only_gain is True and body==active.read_bytes()",body);self.assertIn("'applicationAudioRenderVerified':False",body)
    def test_canonical_wav_and_exact_gain_integer_range(self):
        for index,total in enumerate(w.TOTALS):
            raw=w.wave_bytes(index,total);n,pcm=w.parse_wav(raw);self.assertEqual(n,total);self.assertEqual(len(pcm),total*2)
            self.assertTrue(all(v%4==0 and -16380<=v<=16380 for v, in struct.iter_unpack('<h',pcm)))
            for at in (4,16,20,22,24,28,32,34,40):
                bad=bytearray(raw);bad[at]^=1
                with self.subTest(at=at),self.assertRaises(RuntimeError):w.parse_wav(bytes(bad))
            with self.assertRaises(RuntimeError):w.parse_wav(raw[:-2])
    def test_independent_exact_pcm_original_edited_and_validator(self):
        import aaf_export
        waveforms={aid:w.wave_bytes(i,total) for i,(aid,total) in enumerate(zip(w.IDS,w.TOTALS,strict=True))}
        class Memory:
            def __init__(self,body):self.body=body
            def read_bytes(self):return self.body
        def fake_reader(aid):
            return {'id':aid,'type':'audio','hasAudio':True,'name':aid+'.wav','duration':w.TOTALS[w.IDS.index(aid)]/w.CLOCK,'aafMonoSource':True,'aafPcmSource':{'samples':w.TOTALS[w.IDS.index(aid)]}},Memory(waveforms[aid])
        validator=lambda raw:w.validate_registry(raw,fake_reader)
        original=None
        for rows,gains in ((o.ROWS,o.GAINS),(o.EDITED,o.EDITED_GAINS)):
            native=o.native_from_report(o.expected_report(rows,gains));native.update(version=1,id='test',name='test',width=1280,height=720,tracks=[{'id':'aaf-audio','type':'audio'}]);native['clips']=[{**c,'trackId':'aaf-audio'} for c in native['clips']]
            self.assertEqual(aaf_export.ready(native,validator,audio_only=True,audio_only_gain=True),o.expected_plan(rows,gains))
            pcm=w.materialize_native(native,fake_reader);self.assertEqual(pcm,w.independent_pcm(rows,gains));self.assertEqual(len(pcm),49920*2)
            for (at,src,span,index),gain in zip(rows,gains,strict=True):
                ppm=1000000 if gain is None else gain
                self.assertEqual(struct.unpack_from('<h',pcm,at*w.U*2)[0],w.sample(index,src*w.U)*ppm//1000000)
            cursor=0
            for at,src,span,index in rows:
                self.assertEqual(pcm[cursor*2:at*w.U*2],b'\0\0'*(at*w.U-cursor));cursor=(at+span)*w.U
            if original is None:original=pcm
            else:self.assertNotEqual(original,pcm)
        bad=native.copy();bad['clips']=[dict(c) for c in native['clips']];bad['clips'][1]['volume']=.333333
        with self.assertRaises(RuntimeError):validator(bad)
if __name__=='__main__':unittest.main()
