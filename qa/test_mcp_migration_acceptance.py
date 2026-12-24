"""Exact operator checklist / native EDL and FCPXML snapshots via official SDK."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_migration_acceptance import inspect
from mcp_read_store import ReadFault
import fcpxml_export
import fcpxml_import
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from rec709_export import NEUTRAL

TOKEN='a'*32
FLAG='--approve-migration-acceptance'
TOOL='get_approved_migration_acceptance_preflight'
PRIVATE='PRIVATE_SYNTHETIC_MIGRATION'
SUFFIXES=('.checklist.json','.original.cutstudio.json','.reopened.cutstudio.json')


def fixture(loss=True):
    asset={'id':'src','name':PRIVATE+'.mp4','type':'video','duration':1,'width':320,'height':180,'hasAudio':False}
    src={'version':1,'id':'legacy','name':PRIVATE,'fps':30,'width':1280,'height':720,
         'tracks':[{'id':'v','type':'visual','muted':False}],'assets':[asset],
         'clips':[dict(NEUTRAL,id='one',kind='video',trackId='v',start=0,duration=.5,sourceIn=0,
                       assetId='src',brightness=.2 if loss else 0)],'markers':[],'exportRange':{}}
    reopened={**src,'id':'reopened','clips':[dict(src['clips'][0],brightness=0,volume=0)]}
    checklist={'version':1,'format':'edl','expectedCuts':1,'expectedSources':1,'expectedEffectCuts':int(loss),
               'requiredLossesAbsent':['video-effects']}
    return [json.dumps(x).encode() for x in (checklist,src,reopened)]


def fcpxml_fixture(loss=False):
    # Exercise actual native validation, export and import entry functions,
    # with isolated registered metadata; no disk media, subprocess or probe.
    import server
    fps=50
    assets={aid:{'id':aid,'type':'video','name':PRIVATE+aid+'.mp4','duration':2,
                 'width':320,'height':180,'hasAudio':False,'reverseSource':{'fps':fps,'frames':100},
                 'sourceTechnical':{'container':'mp4','videoCodec':'h264','videoProfile':'baseline',
                     'declaredRate':'50/1','clockStatus':'timescale_reported','audioTrackCount':0,'audioCodecs':[]},
                 'sourceMetadata':{'timecode':'00:00:00:00'},
                 'sourceColor':{'color_primaries':'bt709','color_transfer':'bt709','color_space':'bt709',
                                'color_range':'tv','pix_fmt':'yuv420p'}}
            for aid in ('a','b')}
    refs={aid:(a,Path('/__cut_studio_fixture_only__')/(aid+'.mp4')) for aid,a in assets.items()}
    validate=lambda doc:server.validate(doc,isolated_assets=refs)
    original=validate({'version':1,'id':'fcpxml-orig','name':PRIVATE,
             'width':1280,'height':720,'fps':fps,'tracks':[{'id':'v','type':'visual'}],
             'assets':list(assets.values()),'clips':[
                 {'id':'a1','kind':'video','trackId':'v','assetId':'a','start':2/fps,'duration':8/fps,'sourceIn':4/fps,
                  'brightness':.2 if loss else 0},
                 {'id':'b1','kind':'video','trackId':'v','assetId':'b','start':14/fps,'duration':7/fps,'sourceIn':5/fps},
                 {'id':'a2','kind':'video','trackId':'v','assetId':'a','start':21/fps,'duration':6/fps,'sourceIn':40/fps}],
             'markers':[{'id':'m1','name':PRIVATE,'time':4/fps}] if loss else [],
             'exportRange':{'in':2/fps,'out':20/fps} if loss else {}})
    xml=fcpxml_export.export_fcpxml(original,refs.__getitem__,None,
          offline_source=lambda aid:(assets[aid]['width'],assets[aid]['height'],100))
    reopened=fcpxml_import.import_fcpxml({'xml':xml['xml'],'assetIds':list(assets)},refs.__getitem__,validate)['project']
    checklist={'version':1,'format':'fcpxml','expectedCuts':3,'expectedSources':2,
               'expectedEffectCuts':int(loss),'requiredLossesAbsent':[]}
    return [json.dumps(x).encode() for x in (checklist,original,reopened)],xml


def changed(raws,index,change):
    copies=list(raws);obj=json.loads(copies[index]);change(obj)
    copies[index]=json.dumps(obj).encode();return copies


async def run(root,raws,negative=False):
    d=root/'mcp-media-import';d.mkdir(mode=0o700,exist_ok=True)
    paths=[]
    for ending,raw in zip(SUFFIXES,raws):
        p=d/(TOKEN+ending);p.write_bytes(raw);p.chmod(0o600);paths.append(p)
    hashes=[sha256(raw).hexdigest() for raw in raws]
    if negative:
        async with stdio_client(parameters(root)) as (recv,send):
            async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                await client.initialize()
                assert TOOL not in {x.name for x in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,TOKEN,*hashes)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            async def call(args,code=None):
                result=await client.call_tool(TOOL,args);r=result.model_dump_json()
                for secret in (PRIVATE,str(root),TOKEN,*hashes,'/private/noecho'):
                    assert secret not in r
                if code:assert result.is_error and code in r,result
                else:assert not result.is_error,result
                return result.structured_content
            report=await call({'approval_id':TOKEN});assert report==inspect(*raws)
            if negative:
                await call({'approval_id':'b'*32},'MIGRATION_ACCEPTANCE_NOT_APPROVED')
                await call({'approval_id':TOKEN,'path':'/private/noecho'},'INVALID_MIGRATION_ACCEPTANCE_ARGUMENTS')
                for i,code in enumerate(('MIGRATION_ACCEPTANCE_DIGEST_MISMATCH','MIGRATION_ACCEPTANCE_ORIGINAL_DIGEST_MISMATCH','MIGRATION_ACCEPTANCE_REOPENED_DIGEST_MISMATCH')):
                    try:paths[i].write_bytes(raws[i]+b' ');await call({'approval_id':TOKEN},code)
                    finally:paths[i].write_bytes(raws[i])
            assert all(p.read_bytes()==r for p,r in zip(paths,raws))
            return report


class MigrationAcceptanceQA(unittest.TestCase):
    def test_actual_sdk_missing_and_needs_user_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            loss=asyncio.run(run(root,fixture(),True))
            self.assertEqual(loss['decision'],'requirements_missing')
            self.assertEqual(loss['missingRequirements'],['effect_cut_count','required_loss_absence'])
            self.assertEqual(loss['unsupportedLosses'],[{'code':'video-effects','count':1}])
            self.assertTrue(loss['cutTimingAndSourceBindingMatch'])
            self.assertFalse(loss['userAcceptanceRecorded'])
            fine=asyncio.run(run(root,fixture(False)))
            self.assertEqual(fine['decision'],'needs_user_approval')
            self.assertFalse(fine['userAcceptanceRecorded'])
            self.assertFalse(fine['externalHostVerified'])
            self.assertEqual(sorted(x.name for x in root.iterdir()),['mcp-media-import','projects'])
            self.assertFalse(list((root/'projects').iterdir()))
    def test_count_agreement_does_not_hide_wrong_cut_binding(self):
        raws=fixture(False);reopened=json.loads(raws[2]);reopened['clips'][0]['sourceIn']=.1
        result=inspect(raws[0],raws[1],json.dumps(reopened).encode())
        self.assertEqual(result['missingRequirements'],['cut_timing_source_binding'])


class FCPXMLMigrationAcceptanceQA(unittest.TestCase):
    def test_native_roundtrip_real_sdk_and_loss_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            raws,native=fcpxml_fixture()
            self.assertIn('<gap name="Gap" offset="0s" start="0s" duration="1/25s"',native['xml'])
            self.assertIn('<gap name="Gap" offset="1/5s" start="0s" duration="2/25s"',native['xml'])
            exact=asyncio.run(run(root,raws,True))
            self.assertEqual(exact['format'],'fcpxml')
            self.assertEqual(exact['decision'],'needs_user_approval')
            self.assertEqual(exact['nativePreflightStatus'],'ready')
            self.assertEqual(exact['counts'],{'originalCuts':3,'reopenedCuts':3,'originalSources':2,'reopenedSources':2,
                                               'originalEffectCuts':0,'reopenedEffectCuts':0})
            self.assertTrue(exact['cutTimingAndSourceBindingMatch'] and exact['registeredSourceMetadataMatch'])
            self.assertFalse(any(exact[k] for k in ('userAcceptanceRecorded','externalHostVerified','mediaOpened','exported')))
            self.assertTrue(all(c['volume']==0 for c in json.loads(raws[2])['clips']))
            self.assertEqual(exact['missingRequirements'],[])
            lossy,_=fcpxml_fixture(True);result=asyncio.run(run(root,lossy))
            self.assertEqual(result['nativePreflightStatus'],'review')
            self.assertEqual(result['decision'],'requirements_missing')
            self.assertEqual(result['unsupportedLosses'],[{'code':'video-effects','count':1},{'code':'markers','count':1},
                                                         {'code':'export-range','count':1}])
            # All omissions are fatal even when the operator did not declare
            # any required absence codes.
            self.assertEqual(result['missingRequirements'],['effect_cut_count','required_loss_absence'])
            self.assertEqual(sorted(p.name for p in root.iterdir()),['mcp-media-import','projects'])
            self.assertEqual(list((root/'projects').iterdir()),[])

    def test_same_counts_wrong_timing_or_profile_or_source_rejected(self):
        raws,_=fcpxml_fixture()
        checks=(
            (lambda p:p['clips'][1].update(sourceIn=.12),'cut_timing_source_binding'),
            (lambda p:p['clips'][1].update(start=.26),'cut_timing_source_binding'),
            (lambda p:p['clips'][1].update(assetId='a') or p['clips'][2].update(assetId='b'),'cut_timing_source_binding'),
            (lambda p:p.update(width=1920,height=1080),'sequence_profile'),
            (lambda p:p['assets'][0].update(sourceMetadata={'changed':True}),'registered_source_metadata'),
            (lambda p:p['clips'][0].update(volume=.5),'reopened_unexpected_changes'),
            (lambda p:p['clips'][0].update(brightness=.2),'reopened_unexpected_changes'),
            (lambda p:p.update(markers=[{'id':'m2','name':PRIVATE,'time':.1}]),'reopened_unexpected_changes'))
        for change,code in checks:
            with self.subTest(code=code):
                report=inspect(*changed(raws,2,change))
                self.assertEqual(report['decision'],'requirements_missing')
                self.assertIn(code,report['missingRequirements'])

    def test_unsupported_sources_and_ranges_never_claim_acceptance(self):
        raws,_=fcpxml_fixture()
        checks=(
            (lambda p:p['assets'][0].update(hasAudio=True),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0].pop('reverseSource'),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0]['reverseSource'].update(fps=25),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0].update(sourceMetadata={'timecode':'01:00:00:00'}),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0].update(sourceColor={'color_transfer':'smpte2084'}),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0].update(integerVfrSeek=True),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['assets'][0].update(sourceTechnical={'declaredRate':'25/1'}),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED'),
            (lambda p:p['clips'][0].update(sourceIn=1.98),'MIGRATION_ACCEPTANCE_FCPXML_SOURCE_RANGE_INVALID'),
            (lambda p:p['clips'][0].update(speedCurve=[]),'MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED'),
            (lambda p:p['tracks'][0].update(role='caption'),'MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED'),
            (lambda p:p['clips'][0].update(maskX=.7),'MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED'),
            (lambda p:p['clips'][0].update(brightness=False),'MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED'))
        for change,code in checks:
            with self.subTest(code=code):
                with self.assertRaisesRegex(ReadFault,code):inspect(*changed(raws,1,change))


if __name__=='__main__':
    if len(sys.argv)==5:
        root=Path(sys.argv[1]);raws=[Path(arg).read_bytes() for arg in sys.argv[2:]]
        print(json.dumps(asyncio.run(run(root,raws))))
    else:unittest.main()
