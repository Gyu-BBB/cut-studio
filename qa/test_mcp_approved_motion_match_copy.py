"""Official SDK/private-copy and exact native dip settings tests."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from dissolve_edit import preview_motion_match, motion_match_copy
from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

PREVIEW='preview_motion_match'
APPLY='apply_approved_motion_match_copy'
NAME='PRIVATE_SYNTHETIC_MATCH'

def fixture():
    return {'id':'motion-match-source','name':NAME,'version':1,'width':720,'height':720,'fps':24,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':i,'type':'image','duration':5,'name':f'{i}.jpg','width':300,'height':300,'hasAudio':False}
                      for i in ('old','new')],
            'clips':[{'id':i,'kind':'image','trackId':'v1','assetId':i,'sourceIn':0,'start':start,'duration':1}
                     for i,start in (('old',0),('new',.5))]}

def native(model,frames=12):
    return dict(projectId=model['id'],clipId='new',trackId='v1',fromClipId='old',
                durationFrames=frames,dxPercent=12,dyPercent=0,expectedRevision=snapshot_revision(model))

async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)

    request=dict(project_id=model['id'],clip_id='new',track_id='v1',from_clip_id='old',
                 duration_frames=12,dx_percent=12,dy_percent=0,expected_revision=rev)
    if negative:
        for flags in ((),('--enable-motion-match-preview',)):
            async with stdio_client(parameters(root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    assert APPLY not in listed and (PREVIEW in listed)==bool(flags)
                    if flags:
                        assert listed[PREVIEW].annotations.read_only_hint
                        hint=await client.call_tool(PREVIEW,request)
                        assert not hint.is_error and hint.structured_content['overlapFrames']==12,hint
    async with stdio_client(parameters(root,'--approve-motion-match-copy',model['id'],'new','v1','old','12','12','0',rev)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            listed={t.name:t for t in (await client.list_tools()).tools}
            assert not listed[APPLY].annotations.open_world_hint
            async def call(req,err=None):
                result=await client.call_tool(APPLY,req)
                raw=result.model_dump_json()
                assert all(v not in raw for v in (str(root),NAME,'/private/opaque'))
                if err:assert result.is_error and err in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                await call(request|{'from_clip_id':'other'},'MOTION_MATCH_NOT_APPROVED')
                await call(request|{'duration_frames':11},'MOTION_MATCH_NOT_APPROVED')
                await call(request|{'dx_percent':11},'MOTION_MATCH_NOT_APPROVED')
                await call(request|{'dx_percent':16},'INVALID_MOTION_MATCH_COPY_ARGUMENTS')
                await call(request|{'duration_frames':True},'INVALID_MOTION_MATCH_COPY_ARGUMENTS')
                await call(request|{'path':'/private/opaque'},'INVALID_MOTION_MATCH_COPY_ARGUMENTS')
            result=await call(request)
            await call(request,'APPROVAL_ALREADY_USED')
            return result

class MotionMatch(unittest.TestCase):
    def test_pair_bounds(self):
        model=fixture()
        result=motion_match_copy(model,native(model),new_project_id='different')
        self.assertTrue(result['ok'],result)
        self.assertEqual(result['project']['clips'][1]['transition'],
                         {'kind':'matchMove','fromId':'old','duration':.5,'dx':.12,'dy':0})
        self.assertTrue(preview_motion_match(model,native(model,6)|{'dxPercent':-10,'dyPercent':5})['ok'])
        for invalid in (native(model,5),native(model,13),native(model)|{'dxPercent':0},native(model)|{'dxPercent':True}):
            self.assertFalse(preview_motion_match(model,invalid)['ok'])
        for patch in ({'effects':[{'type':'privacyMosaic','enabled':True}]},{'transformKeys':{'opacity':[1]}},
                      {'opacity':.5},{'avPeerId':'external'},{'fadeOut':.1},{'ratePercent':150},
                      {'sourceIn':.9},{'start':1},{'transition':{'kind':'wipeLeft'}}):
            case=copy.deepcopy(model);case['clips'][1].update(patch)
            self.assertFalse(preview_motion_match(case,native(case))['ok'],patch)
        png=copy.deepcopy(model);png['assets'][1]['name']='new.png'
        self.assertFalse(preview_motion_match(png,native(png))['ok'])

    def test_official_sdk_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'projects').mkdir(mode=0o700)
            model=fixture();source=root/'projects'/(model['id']+SUFFIX)
            source.write_text(json.dumps(model));before=source.read_bytes()
            result=asyncio.run(sdk(root,model,True))
            copied=root/'projects'/(result['projectId']+SUFFIX)
            self.assertEqual(json.loads(copied.read_bytes()),motion_match_copy(model,native(model),new_project_id=result['projectId'])['project'])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(set(source.parent.iterdir()),{source,copied})

if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);model=json.loads((root/'projects'/('motion-match-source'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,model))))
    else:unittest.main()
