"""Official SDK/private-copy and exact native spatial_transition geometry tests."""
import asyncio
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from dissolve_edit import SPATIAL_TRANSITION_KINDS, preview_spatial_transition, spatial_transition_copy
from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

PREVIEW='preview_spatial_transition'
APPLY='apply_approved_spatial_transition_copy'
NAME='PRIVATE_SYNTHETIC_SPATIAL'

def fixture():
    return {'id':'spatial_transition-source','name':NAME,'version':1,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':i,'type':'video','duration':1,'name':f'{i}.mp4','width':640,'height':360,'hasAudio':True}
                      for i in ('out','in')],
            'clips':[{'id':i,'kind':'video','trackId':'v1','assetId':i,'sourceIn':0,'start':start,'duration':.4}
                     for i,start in (('out',0),('in',.2))]}

def native(model,frames=4):
    return dict(projectId=model['id'],clipId='in',trackId='v1',fromClipId='out',
                durationFrames=frames,transitionKind='pushLeft',expectedRevision=snapshot_revision(model))

async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    kind=os.environ.get("CUT_STUDIO_QA_SPATIAL_KIND","pushLeft")
    request=dict(project_id=model['id'],clip_id='in',track_id='v1',from_clip_id='out',
                 duration_frames=4,transition_kind=kind,expected_revision=rev)
    if negative:
        for flags in ((),('--enable-spatial-transition-preview',)):
            async with stdio_client(parameters(root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    assert APPLY not in listed and (PREVIEW in listed)==bool(flags)
                    if flags:
                        assert listed[PREVIEW].annotations.read_only_hint
                        hint=await client.call_tool(PREVIEW,request)
                        assert not hint.is_error and hint.structured_content['overlapFrames']==6,hint
    async with stdio_client(parameters(root,'--approve-spatial-transition-copy',model['id'],'in','v1','out','4',kind,rev)) as (recv,send):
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
                await call(request|{'from_clip_id':'other'},'SPATIAL_TRANSITION_NOT_APPROVED')
                await call(request|{'duration_frames':5},'SPATIAL_TRANSITION_NOT_APPROVED')
                await call(request|{'transition_kind':'pushRight'},'SPATIAL_TRANSITION_NOT_APPROVED')
                await call(request|{'transition_kind':'dissolve'},'INVALID_SPATIAL_TRANSITION_COPY_ARGUMENTS')
                await call(request|{'duration_frames':True},'INVALID_SPATIAL_TRANSITION_COPY_ARGUMENTS')
                await call(request|{'path':'/private/opaque'},'INVALID_SPATIAL_TRANSITION_COPY_ARGUMENTS')
            result=await call(request)
            await call(request,'APPROVAL_ALREADY_USED')
            return result

class SpatialTransition(unittest.TestCase):
    def test_pair_bounds(self):
        model=fixture()
        result=spatial_transition_copy(model,native(model),new_project_id='different')
        self.assertTrue(result['ok'],result)
        self.assertEqual(result['project']['clips'][1]['transition'],
                         {'kind':'pushLeft','fromId':'out','duration':.13333333,'overlapDuration':.2})
        self.assertNotIn('overlapDuration',spatial_transition_copy(model,native(model,6),new_project_id='different')['project']['clips'][1]['transition'])
        for kind in SPATIAL_TRANSITION_KINDS:
            result=spatial_transition_copy(model,native(model)|{'transitionKind':kind},new_project_id='different')
            self.assertEqual(result['project']['clips'][1]['transition']['kind'],kind)
            self.assertEqual(result['transitionKind'],kind)
        invalid=preview_spatial_transition(model,native(model)|{'transitionKind':'dissolve'})
        self.assertEqual(invalid['error']['code'],'BAD_SPATIAL_TRANSITION_KIND')
        self.assertFalse(preview_spatial_transition(model,native(model,7))['ok'])
        for patch in ({'trackMatte':{'track':'other'}},{'transformKeys':{'opacity':[1]}},
                      {'opacity':.5},{'avPeerId':'external'},{'fadeOut':.1},{'ratePercent':150},
                      {'sourceIn':.9},{'start':.4},{'transition':{'kind':'pushLeft'}}):
            case=copy.deepcopy(model);case['clips'][1].update(patch)
            self.assertFalse(preview_spatial_transition(case,native(case))['ok'],patch)
        image=copy.deepcopy(model)
        image['assets'][1].update(type='image',name='picture.jpg')
        image['clips'][1]['kind']='image'
        self.assertTrue(preview_spatial_transition(image,native(image))['ok'])
        image['assets'][1]['name']='picture.png'
        self.assertFalse(preview_spatial_transition(image,native(image))['ok'])
        layered=copy.deepcopy(model)
        layered['tracks'].insert(0,{'id':'lower','type':'visual','name':'Lower'})
        layered['clips'].append({**model['clips'][0],'id':'under','trackId':'lower'})
        self.assertFalse(preview_spatial_transition(layered,native(layered))['ok'])

    def test_official_sdk_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'projects').mkdir(mode=0o700)
            model=fixture();source=root/'projects'/(model['id']+SUFFIX)
            source.write_text(json.dumps(model));before=source.read_bytes()
            result=asyncio.run(sdk(root,model,True))
            copied=root/'projects'/(result['projectId']+SUFFIX)
            self.assertEqual(json.loads(copied.read_bytes()),spatial_transition_copy(model,native(model),new_project_id=result['projectId'])['project'])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(set(source.parent.iterdir()),{source,copied})

if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);model=json.loads((root/'projects'/('spatial_transition-source'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,model))))
    else:unittest.main()
