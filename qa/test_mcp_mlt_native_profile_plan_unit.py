"""Pure declaration-only exact staged approval v2 tests; no SDK/native process."""
import ast,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

from mcp_mlt_native_profile_plan import ApprovedMltNativeProfilePlanStore,assess
from mcp_mlt_elementary_plan import ApprovedMltElementaryPlanStore,assess as legacy
from mcp_read_store import ReadFault
from qa.test_mcp_mlt_elementary_plan_unit import expected as v1_expected,RAW as V1

ROOT=Path(__file__).resolve().parents[1]
TOKEN='4'*32
FORM='cut-studio-mlt-elementary-native-profiles-v2'
CASES=((720,1280,50,9,16),(720,720,60,1,1))

def authored(index):
    w,h,fps,n,d=CASES[index]
    return (f'<mlt><profile width="{w}" height="{h}" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="{n}" display_aspect_den="{d}" frame_rate_num="{fps}" frame_rate_den="1" colorspace="709"/>'
            '<producer id="secretProducer"><property name="resource">privateAsset.mov</property><property name="mlt_service">avformat</property><property name="length">4</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>'
            '<playlist id="privateTimeline"><blank length="1"/><entry producer="secretProducer" in="1" out="1"/><blank length="1"/><entry producer="secretProducer" in="3" out="3"/></playlist></mlt>').encode()

def expected(raw,index):
    w,h,fps,n,d=CASES[index];sources=[{'sourceOrdinal':1,'declaredFrames':4}]
    cuts=[{'sourceOrdinal':1,'startFrame':a,'endFrameExclusive':b,'sourceInFrame':c,'sourceOutFrameExclusive':e} for a,b,c,e in ((1,2,1,2),(3,4,3,4))]
    plan={'profile':FORM,'projectSha256':hashlib.sha256(raw).hexdigest(),'width':w,'height':h,'fps':fps,'sources':sources,'cuts':cuts,
          'gapCount':2,'frames':4,'gapTimingOnly':True,'originalPathsUsed':False,'sourceIdentityVerified':False,'hostVerified':False,'renderParityVerified':False}
    pin=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
    return {'kind':'mlt_native_profile_declared_clock_plan','profile':FORM,'planSha256':pin,'width':w,'height':h,'fps':fps,
            'declaredDisplayAspectNumerator':n,'declaredDisplayAspectDenominator':d,'declaredSquarePixels':True,'declaredProgressive':True,
            'sourceCount':1,'declaredSources':sources,'cutCount':2,'cutFrames':2,'gapCount':2,'gapFrames':2,'totalFrames':4,
            'declarationsOnly':True,'originalPathsUsed':False,'sourceIdentityVerified':False,'selectedSourceClockVerified':False,'hostVerified':False,'renderParityVerified':False,'projectWritten':False}

class NativeProfileMcp(unittest.TestCase):
    def test_two_independent_profiles_and_no_source_access(self):
        for i in range(2):
            raw=authored(i)
            with patch('mlt_elementary_import.preview',side_effect=AssertionError('media preview prohibited')),patch('mlt_elementary_import.subprocess.run',side_effect=AssertionError('media probe prohibited')),patch('mlt_elementary_import.stream_probe',side_effect=AssertionError('media stream prohibited')),patch('mlt_elementary_import.packet_probe',side_effect=AssertionError('media packet prohibited')):
                self.assertEqual(assess(raw),expected(raw,i))
            wire=json.dumps(assess(raw));self.assertTrue(all(x not in wire for x in ('privateAsset','secretProducer','privateTimeline','sourceInFrame','sourceOutFrameExclusive','cuts')))
            self.assertNotEqual(assess(raw.replace(b'in="1" out="1"',b'in="0" out="0"'))['planSha256'],assess(raw)['planSha256'])
            with self.assertRaises(ValueError):legacy(raw)
        # HD v1 has exact historical response. Explicit v2 mode is distinct
        # even for a graph in the overlapping set, with a different plan hash.
        self.assertEqual(legacy(V1),v1_expected())
        new=assess(V1);self.assertEqual(new['profile'],FORM);self.assertNotEqual(new['planSha256'],v1_expected()['planSha256'])
        self.assertNotEqual(new['kind'],v1_expected()['kind'])
    def test_closed_grammar_and_max_rate_timing(self):
        raw=authored(1)
        for variant in (raw.replace(b'display_aspect_num="1"',b'display_aspect_num="2"'),raw.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),
                        raw.replace(b'width="720"',b'width="721"'),raw.replace(b'progressive="1"',b'progressive="0"'),
                        raw.replace(b'privateAsset.mov',b'../privateAsset.mov'),raw.replace(b'privateAsset.mov',b'https://privateAsset.mov'),
                        raw.replace(b'</playlist>',b'<filter/></playlist>'),raw.replace(b'</mlt>',b'<tractor/></mlt>'),
                        raw.replace(b'audio_index">-1',b'audio_index">0'),raw.replace(b'<mlt>',b'<!DOCTYPE mlt><mlt>')):
            with self.assertRaises(ValueError):assess(variant)
        last=raw.replace(b'<blank length="1"/><entry producer="secretProducer" in="1" out="1"/><blank length="1"/>',b'<blank length="107999"/>')
        self.assertEqual((assess(last)['cutFrames'],assess(last)['gapFrames'],assess(last)['totalFrames']),(1,107999,108000))
        with self.assertRaises(ValueError):assess(last.replace(b'107999',b'108000'))
    def test_exact_private_stage_and_cross_preview_refusal(self):
        raw=authored(0);digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.mlt');stage.write_bytes(raw);stage.chmod(0o600)
            prior=root/'projects'/'untouched';prior.write_bytes(b'private sentinel')
            new=ApprovedMltNativeProfilePlanStore(root,(TOKEN,digest));old=ApprovedMltElementaryPlanStore(root,(TOKEN,digest))
            try:
                with patch.object(new,'list_projects',side_effect=AssertionError('project access prohibited')),patch.object(new,'_read',side_effect=AssertionError('project access prohibited')):
                    self.assertEqual(new.get_approved_mlt_native_profile_plan(TOKEN),expected(raw,0))
                with self.assertRaisesRegex(ReadFault,'MLT_ELEMENTARY_PLAN_UNSUPPORTED'):old.get_approved_mlt_elementary_plan(TOKEN)
                self.assertFalse(hasattr(old,'get_approved_mlt_native_profile_plan'))
                self.assertFalse(hasattr(new,'get_approved_mlt_elementary_plan'))
                with self.assertRaisesRegex(ReadFault,'MLT_NATIVE_PROFILE_PLAN_NOT_APPROVED'):new.get_approved_mlt_native_profile_plan('5'*32)
                stage.write_bytes(authored(1))
                with self.assertRaisesRegex(ReadFault,'MLT_NATIVE_PROFILE_PLAN_DIGEST_MISMATCH'):new.get_approved_mlt_native_profile_plan(TOKEN)
                stage.write_bytes(raw);stage.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'MLT_NATIVE_PROFILE_PLAN_SOURCE_UNAVAILABLE'):new.get_approved_mlt_native_profile_plan(TOKEN)
                stage.chmod(0o600)
                self.assertEqual(new.get_approved_mlt_native_profile_plan(TOKEN),expected(raw,0))
            finally:new.close();old.close()
            self.assertEqual(stage.read_bytes(),raw);self.assertEqual(prior.read_bytes(),b'private sentinel')
            self.assertEqual(list(stage.parent.iterdir()),[stage]);self.assertEqual(set(root.iterdir()),{root/'projects',root/'mcp-media-import'})
            for token,pin in (('../private',digest),(TOKEN,'0'*63)):
                with self.assertRaisesRegex(ReadFault,'INVALID_MLT_NATIVE_PROFILE_PLAN_APPROVAL'):ApprovedMltNativeProfilePlanStore(root,(token,pin))
    def test_exclusive_and_typed_source_scope(self):
        src=(ROOT/'cutstudio_mcp.py').read_text();tree=ast.parse(src)
        def function(name):return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
        f=function('create_mlt_native_profile_plan_server');self.assertEqual([n.name for n in f.body if isinstance(n,ast.FunctionDef)],['get_approved_mlt_native_profile_plan'])
        self.assertIn('readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False',ast.get_source_segment(src,f))
        self.assertIsInstance(f.body[-1],ast.Return);main=function('main')
        gate=next(n for n in main.body if isinstance(n,ast.If) and ast.unparse(n.test)=='args.approve_mlt_native_profile_plan is not None')
        self.assertIsInstance(gate.body[-1],ast.Return);self.assertIn('store.close()',ast.unparse(gate))
        self.assertIn("modes.add_argument('--approve-mlt-native-profile-plan'",src);self.assertIn("'INVALID_MLT_NATIVE_PROFILE_PLAN_ARGUMENTS'",src)
        schema=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MltNativeProfilePlan')
        self.assertEqual({n.target.id for n in schema.body if isinstance(n,ast.AnnAssign)},set(expected(authored(0),0)))
        self.assertIn('le=108000',ast.get_source_segment(src,schema))
        report=(ROOT/'mcp_capability_report.py').read_text();self.assertIn("('--approve-mlt-native-profile-plan',('get_approved_mlt_native_profile_plan',),'read_only',True,False",report)
        self.assertNotIn('get_approved_mlt_native_profile_plan',report.split('DEFAULT_TOOLS=',1)[1].split('class CapabilityMode',1)[0])
        self.assertIn('approve-mlt-elementary-plan approve-mlt-native-profile-plan',(ROOT/'mcp_feature_routing.py').read_text())
if __name__=='__main__':unittest.main()
