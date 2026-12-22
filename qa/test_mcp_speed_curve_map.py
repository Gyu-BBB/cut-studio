"""Actual MCP SDK approval, ACL and known deterministic saved map receipt."""
import asyncio
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_speed_curve_map import saved_speed_curve_map
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_speed_curve_map'
FLAG='--approve-speed-curve-map'
ID='native-read-speed-curve'
SECRET='PRIVATE_SYNTHETIC_SPEED_SOURCE'


def fixture():
    return {'id':ID,'version':1,'name':SECRET,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v','type':'visual'}],
            'clips':[{'id':'clip','kind':'video','trackId':'v','assetId':'asset','start':.1,
                      'duration':.6,'sourceIn':7/30,'speedCurve':'linear-custom-135'}],
            'assets':[{'id':'asset','type':'video','duration':34/30,'width':160,'height':90,
                       'hasAudio':False,'reverseSource':{'fps':30,'frames':34},
                       'name':SECRET,'path':'/tmp/private-source-must-not-echo.mp4'}]}


def request(doc):
    return dict(projectId=doc['id'],clipId='clip',trackId='v',expectedRevision=snapshot_revision(doc))


async def sdk(root,model,negative=False):
    kwargs=dict(project_id=model['id'],clip_id='clip',track_id='v',expected_revision=snapshot_revision(model))
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as client:
                await client.initialize()
                assert TOOL not in [t.name for t in (await client.list_tools()).tools]
    async with stdio_client(parameters(root,FLAG,kwargs['project_id'],'clip','v',kwargs['expected_revision'])) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as client:
            await client.initialize()
            tool=next(t for t in (await client.list_tools()).tools if t.name==TOOL)
            assert tool.annotations.read_only_hint and not tool.annotations.destructive_hint
            async def call(args,code=None):
                result=await client.call_tool(TOOL,args)
                raw=result.model_dump_json()
                assert SECRET not in raw and '/tmp/private' not in raw and str(root) not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                for change in ({'clip_id':'different'},{'track_id':'different'},{'project_id':'different'},
                               {'expected_revision':'sha256:'+'0'*64}):
                    await call(kwargs|change,'SPEED_CURVE_MAP_NOT_APPROVED')
                await call(kwargs|{'path':'/tmp/private-injected.mp4'},'INVALID_SPEED_CURVE_MAP_ARGUMENTS')
                file=root/'projects'/(model['id']+SUFFIX)
                original=file.read_bytes();other=deepcopy(model);other['clips'][0]['speedCurve']='linear-150-50'
                file.write_text(json.dumps(other))
                await call(kwargs,'REVISION_MISMATCH')
                file.write_bytes(original)
            receipt=await call(kwargs)
            assert await call(kwargs)==receipt
            return receipt


class SpeedCurveMapTest(unittest.TestCase):
    def test_saved_clock_exact_profiles_and_refusal(self):
        for mode,rate in (('linear-150-50',150),('linear-50-150',50),('linear-custom-135',135),('linear-custom-99',99)):
            doc=fixture();doc['clips'][0]['speedCurve']=mode
            result=saved_speed_curve_map(doc,request(doc))
            self.assertEqual(result['basis'],'saved_native_clock',result)
            expected=[7+int(Fraction(rate*j,100)+Fraction((100-rate)*j*j,1800)) for j in range(18)]
            self.assertEqual(result['sourceFramesByTimelineOffset'],expected)
            self.assertEqual((result['timelineInFrame'],result['timelineOutFrameExclusive']), (3,21))
            self.assertEqual((result['sourceInFrame'],result['sourceOutFrameExclusive']), (7,25))
            self.assertFalse(result['filesVerified'])
        for patch in ({'curveHold':{'frame':3,'frames':2}},{'curveAudio':True},{'maskShape':'ellipse'},
                      {'motionKeys':[{}]},{'speedCurve':'linear-custom-100'},{'ratePercent':True},
                      {'sourceIn':28/30},{'start':.125}):
            doc=fixture();doc['clips'][0].update(patch)
            self.assertIn('error',saved_speed_curve_map(doc,request(doc)),patch)
        doc=fixture();doc['assets'][0]['reverseSource']['fps']=24
        self.assertIn('error',saved_speed_curve_map(doc,request(doc)))
        doc=fixture();doc['assets'][0]['hasAudio']=True
        self.assertIn('error',saved_speed_curve_map(doc,request(doc)))

    def test_approved_official_sdk_is_read_only_and_no_media_directory_needed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);projects=root/'projects';projects.mkdir(mode=0o700)
            doc=fixture();file=projects/(ID+SUFFIX);file.write_text(json.dumps(doc));before=file.read_bytes()
            reply=asyncio.run(sdk(root,doc,True))
            self.assertEqual(reply,saved_speed_curve_map(doc,request(doc)))
            self.assertEqual(file.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])
            self.assertEqual(list(projects.iterdir()),[file])


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/(ID+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
