"""Official SDK scope and native linear endpoint persistence."""
import asyncio
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from motion_split_edit import preview_motion_split,motion_split_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

PREVIEW='preview_motion_split'
APPLY='apply_approved_motion_split_copy'
NAME='PRIVATE_SYNTHETIC_MOTION_SPLIT'
KEYS=[{'t':0,'x':.3,'y':.4,'ease':'linear'},{'t':1,'x':.7,'y':.6,'ease':'linear'}]

def fixture():
    return {'id':'motion-split','name':NAME,'version':1,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':'src','type':'image','duration':5,'name':'shape.png','width':32,'height':32,'hasAudio':False}],
            'clips':[{'id':'target','kind':'image','trackId':'v1','assetId':'src','sourceIn':0,'start':0,'duration':.6,'scale':.16,'motionKeys':copy.deepcopy(KEYS)}]}

def model_request(model):
    return dict(projectId=model['id'],clipId='target',trackId='v1',expectedRevision=snapshot_revision(model),
                atFrame=9)

async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    frame=int(os.environ.get("CUT_STUDIO_QA_MOTION_SPLIT_FRAME","9"))
    request=dict(project_id=model['id'],clip_id='target',track_id='v1',expected_revision=rev,
                 at_frame=frame)
    if negative:
        for flags in ((),('--enable-motion-split-preview',)):
            async with stdio_client(parameters(root,*flags)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={tool.name:tool for tool in (await client.list_tools()).tools}
                    assert APPLY not in tools and (PREVIEW in tools)==bool(flags)
                    if flags:
                        assert tools[PREVIEW].annotations.read_only_hint
                        result=await client.call_tool(PREVIEW,request)
                        assert not result.is_error and result.structured_content['leftFrames']==frame,result
    async with stdio_client(parameters(root,'--approve-motion-split-copy',model['id'],'target','v1',str(frame),rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as client:
            await client.initialize()
            async def call(args,code=None):
                result=await client.call_tool(APPLY,args)
                raw=result.model_dump_json()
                assert NAME not in raw and str(root) not in raw and 'private-noecho' not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                await call(request|{'at_frame':frame+1},'MOTION_SPLIT_NOT_APPROVED')
                await call(request|{'at_frame':True},'INVALID_MOTION_SPLIT_COPY_ARGUMENTS')
                await call(request|{'extra':'private-noecho'},'INVALID_MOTION_SPLIT_COPY_ARGUMENTS')
            output=await call(request)
            await call(request,'APPROVAL_ALREADY_USED')
            return output

class MotionSplit(unittest.TestCase):
    def test_native_model_and_scope(self):
        m=fixture()
        result=motion_split_copy(m,model_request(m),new_project_id='different',right_clip_id='right')
        self.assertTrue(result['ok'],result)
        clips=result['project']['clips']
        self.assertEqual([(c['id'],c['start'],c['duration'],c['sourceIn']) for c in clips],
                         [('target',0,.3,0),('right',.3,.3,0)])
        self.assertEqual(clips[0]['motionKeys'][1],{'t':1,'x':.5,'y':.5,'ease':'linear'})
        self.assertEqual(clips[1]['motionKeys'][0],{'t':0,'x':.5,'y':.5,'ease':'linear','curveA':.5,'curveB':1})
        for at in (1,6,13,17):
            outcome=motion_split_copy(m,model_request(m)|{'atFrame':at},new_project_id='different',right_clip_id='right')
            self.assertTrue(outcome['ok'],outcome)
            self.assertEqual(outcome['leftFrames']+outcome['rightFrames'],18)
        for at in (0,18):
            self.assertFalse(preview_motion_split(m,model_request(m)|{'atFrame':at})['ok'])
        for delta in ({'motionKeys':[KEYS[0]|{'ease':'easeIn'},KEYS[1]]},{'motionKeys':[]},
                      {'motionKeys':[KEYS[0]|{'curveA':.1,'curveB':.9},KEYS[1]]},
                      {'effects':[{'type':'privacyMosaic','enabled':True}]},{'x':.2}):
            changed=copy.deepcopy(m);changed['clips'][0].update(delta)
            self.assertFalse(preview_motion_split(changed,model_request(changed))['ok'],delta)


    def test_official_sdk_once(self):
        with tempfile.TemporaryDirectory() as temp:
            data=Path(temp);(data/'projects').mkdir(mode=0o700)
            project=fixture();source=data/'projects'/('motion-split'+SUFFIX)
            source.write_text(json.dumps(project));old=source.read_bytes()
            result=asyncio.run(sdk(data,project,True))
            copy_file=source.with_name(result['projectId']+SUFFIX)
            self.assertEqual(json.loads(copy_file.read_bytes()),motion_split_copy(project,model_request(project),new_project_id=result['projectId'],right_clip_id=result['rightClipId'])['project'])
            self.assertEqual(source.read_bytes(),old)
            self.assertEqual(set(source.parent.iterdir()),{source,copy_file})

if __name__=='__main__':
    if len(sys.argv)==2:
        data=Path(sys.argv[1]);model=json.loads((data/'projects'/('motion-split'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(data,model))))
    else:unittest.main()
