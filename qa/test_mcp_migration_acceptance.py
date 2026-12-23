"""Exact operator checklist / native EDL snapshots via the official SDK."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_migration_acceptance import inspect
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


if __name__=='__main__':
    if len(sys.argv)==5:
        root=Path(sys.argv[1]);raws=[Path(arg).read_bytes() for arg in sys.argv[2:]]
        print(json.dumps(asyncio.run(run(root,raws))))
    else:unittest.main()
