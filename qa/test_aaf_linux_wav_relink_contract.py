"""Pure source and in-memory waveform/metadata contracts only; no SDK or kernel."""
import hashlib,importlib.util,io,struct,sys,unittest,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'qa'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
w=load('aaf_linux_wav_relink_witness');s=load('aaf_linux_wav_relink_stage');o=load('aaf_linux_typed_audio_only_two_witness');prior=load('aaf_linux_audio_only_two_stage')
def sha(b):return hashlib.sha256(b).hexdigest()
class Contract(unittest.TestCase):
    def test_exact_prior_guards_and_stage(self):
        self.assertNotIn('aaf2',sys.modules);self.assertEqual(s.PRODUCT,w.PINS)
        for name,pin in s.PRODUCT.items():self.assertEqual(sha((ROOT/name).read_bytes()),pin)
        for name,pin in s.WITNESS_PINS.items():self.assertEqual(sha((ROOT/'qa'/name).read_bytes()),pin)
        self.assertEqual(s.WITNESS_PINS['aaf_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        self.assertEqual(s.WITNESS_PINS['aaf_linux_typed_audio_only_two_witness.py'],'33198da2b7d7fca1898391868496025e53e6261d7ab13719a471e047af0d054e')
        prev=(ROOT/'qa/aaf_linux_audio_only_two_stage.py').read_text();new=(ROOT/'qa/aaf_linux_wav_relink_stage.py').read_text().replace('feature/aaf-wav-relink-linux-proof-203','feature/aaf-typed-audio-only-two-source-203').replace('cut-aaf-wav-relink-203','cut-aaf-typed-audio-only-two-203')
        for prefix in ('PRODUCT=','WITNESS_PINS='):
            new=new.replace(next(line for line in new.splitlines() if line.startswith(prefix)),next(line for line in prev.splitlines() if line.startswith(prefix)))
        self.assertEqual(new,prev);self.assertEqual(sha(prev.encode()),'746467e24aee1de07175db7fb6d42b68a6e403754f56ac8b5c16d4e2c4afcef6')
        new=(ROOT/'.github/workflows/aaf-linux-wav-relink-203.yml').read_text().replace('WAV source relink','audio-only two-source').replace('feature/aaf-wav-relink-linux-proof-203','feature/aaf-typed-audio-only-two-source-203').replace('cut-aaf-wav-relink-203','cut-aaf-typed-audio-only-two-203').replace('qa/aaf_linux_wav_relink_stage.py','qa/aaf_linux_audio_only_two_stage.py').replace('/app/aaf_linux_wav_relink_witness.py','/app/aaf_linux_typed_audio_only_two_witness.py')
        self.assertEqual(sha(new.encode()),'15f5dd7e36bd5c92ab2e71ab6437653def2a1bb788878c4df2152964fcb380e6')
    def test_in_memory_pcm16_wav_shape_reject_mutations(self):
        for index,total in enumerate(w.TOTALS):
            raw=w.wave_bytes(index,total);n,pcm=w.parse_wav(raw);self.assertEqual(n,total);self.assertEqual(len(pcm),total*2);self.assertEqual(struct.unpack_from('<h',pcm)[0],w.sample(index,0))
            for at in (4,16,20,22,24,28,32,34,40):
                bad=bytearray(raw);bad[at]^=1
                with self.subTest(at=at),self.assertRaises(RuntimeError):w.parse_wav(bytes(bad))
            with self.assertRaises(RuntimeError):w.parse_wav(raw[:-2])
    def test_independent_pcm_timeline_semantics(self):
        self.assertEqual(w.TOTALS,o.TOTALS);self.assertEqual(w.IDS,o.ASSET_IDS)
        original=w.independent_pcm(o.ROWS);edited=w.independent_pcm(o.EDITED)
        self.assertEqual(len(original),len(edited));self.assertNotEqual(original,edited)
        for rows,pcm in ((o.ROWS,original),(o.EDITED,edited)):
            cursor=0
            for at,src,span,index in rows:
                self.assertEqual(pcm[cursor*2:at*w.U*2],b'\0\0'*(at*w.U-cursor))
                self.assertEqual(struct.unpack_from('<h',pcm,at*w.U*2)[0],w.sample(index,src*w.U))
                cursor=(at+span)*w.U
            self.assertEqual(len(pcm),cursor*2)
    def test_validator_and_planner_pure(self):
        import aaf_export
        def fake_reader(aid):
            return {'id':aid,'type':'audio','hasAudio':True,'name':aid+'.wav','duration':w.TOTALS[w.IDS.index(aid)]/w.CLOCK,'aafMonoSource':True,'aafPcmSource':{'samples':w.TOTALS[w.IDS.index(aid)]}},None
        native=o.native_from_report(o.expected_report(o.ROWS));native.update(version=1,id='test',name='test',width=1280,height=720,tracks=[{'id':'aaf-audio','type':'audio'}]);native['clips']=[{**c,'trackId':'aaf-audio','volume':1} for c in native['clips']]
        validator=lambda raw:w.validate_registry(raw,fake_reader)
        self.assertEqual(aaf_export.ready(native,validator,audio_only=True),o.expected_plan(o.ROWS))
        self.assertEqual(aaf_export.ready(o.native_edited(native),validator,audio_only=True),o.expected_plan(o.EDITED))
        self.assertEqual(aaf_export.ready(validator(native),validator,audio_only=True),o.expected_plan(o.ROWS))
if __name__=='__main__':unittest.main()
