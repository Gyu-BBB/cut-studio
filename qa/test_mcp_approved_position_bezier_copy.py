"""Official SDK scope and native linear endpoint persistence."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from mcp_position_bezier import preview_position_bezier,position_bezier_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

PREVIEW='preview_position_bezier'
APPLY='apply_approved_position_bezier_copy'
NAME='PRIVATE_SYNTHETIC_POSITION_BEZIER'
BASE=[{'t':0,'x':.25,'y':.5,'ease':'linear'},{'t':1,'x':.75,'y':.5,'ease':'linear'}]
KEYS=[{**BASE[0],'ease':'bezier','bezier1':.2,'bezier2':.8,'bezierTime1':0.0,'bezierTime2':0.0},BASE[1]]

def fixture():
    return {'id':'position-bezier','name':NAME,'version':1,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':'src','type':'image','duration':5,'name':'shape.png','width':32,'height':32,'hasAudio':False}],
            'clips':[{'id':'target','kind':'image','trackId':'v1','assetId':'src','sourceIn':0,'start':0,
                      'duration':.6,'scale':.16,'motionKeys':copy.deepcopy(BASE)}]}

def model_request(model):
    return dict(projectId=model['id'],clipId='target',trackId='v1',expectedRevision=snapshot_revision(model),
                time1Percent=0,time2Percent=0,progress1Percent=20,progress2Percent=80)


async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    request=dict(project_id=model['id'],clip_id='target',track_id='v1',expected_revision=rev,
                 time1_percent=0,time2_percent=0,progress1_percent=20,progress2_percent=80)
    if negative:
        for flags in ((),('--enable-position-bezier-preview',)):
            async with stdio_client(parameters(root,*flags)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={tool.name:tool for tool in (await client.list_tools()).tools}
                    assert APPLY not in tools and (PREVIEW in tools)==bool(flags)
                    if flags:
                        assert tools[PREVIEW].annotations.read_only_hint
                        result=await client.call_tool(PREVIEW,request)
                        assert not result.is_error and result.structured_content['durationFrames']==18,result
    async with stdio_client(parameters(root,'--approve-position-bezier-copy',model['id'],'target','v1','0','0','20','80',rev)) as (r,w):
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
                await call(request|{'time2_percent':1},'POSITION_BEZIER_NOT_APPROVED')
                await call(request|{'time2_percent':True},'INVALID_POSITION_BEZIER_COPY_ARGUMENTS')
                await call(request|{'progress2_percent':101},'INVALID_POSITION_BEZIER_COPY_ARGUMENTS')
                await call(request|{'extra':'private-noecho'},'INVALID_POSITION_BEZIER_COPY_ARGUMENTS')
                source=root/'projects'/('position-bezier'+SUFFIX)
                old=source.read_bytes()
                changed=copy.deepcopy(model);changed['clips'][0]['scale']=.17
                source.write_text(json.dumps(changed))
                await call(request,'REVISION_MISMATCH')
                source.write_bytes(old)
            output=await call(request)
            await call(request,'APPROVAL_ALREADY_USED')
            return output

class PositionBezier(unittest.TestCase):
    def test_native_model_and_scope(self):
        m=fixture()
        result=position_bezier_copy(m,model_request(m),new_project_id='different')
        expected=copy.deepcopy(m);expected['id']='different';expected['clips'][0]['motionKeys']=KEYS
        self.assertEqual(result['project'],expected)
        for edits in ({'motionKeys':[BASE[0]]},{'motionKeys':[BASE[0],BASE[1],BASE[1]]},
                      {'motionKeys':[{**BASE[0],'t':.1},BASE[1]]},
                      {'motionKeys':[{**KEYS[0],'curveA':.1,'curveB':.9},BASE[1]]},
                      {'motionKeys':[{**BASE[0],'x':False},BASE[1]]},
                      {'motionKeys':[BASE[0],{**BASE[1],'x':BASE[0]['x']}]},
                      {'transformKeys':{'scale':[{'t':0,'v':1}]}},{'effects':[{'type':'privacyMosaic'}]},
                      {'x':.2},{'duration':3},{'endX':.7},{'kind':'video'},{'sourceIn':1}):
            changed=copy.deepcopy(m);changed['clips'][0].update(edits)
            self.assertFalse(preview_position_bezier(changed,model_request(changed))['ok'],edits)
        self.assertFalse(preview_position_bezier(m,model_request(m)|{'time1Percent':30,'time2Percent':20})['ok'])
        self.assertFalse(preview_position_bezier(m,model_request(m)|{'progress1Percent':80,'progress2Percent':20})['ok'])
        shaped=copy.deepcopy(m);shaped['clips'][0]['motionKeys']=KEYS
        self.assertEqual(preview_position_bezier(shaped,model_request(shaped))['error']['code'],'POSITION_BEZIER_NO_CHANGE')
        result=position_bezier_copy(shaped,model_request(shaped)|{'time2Percent':35},new_project_id='updated')
        self.assertTrue(result['ok'],result)
        self.assertEqual(result['before'],{'ease':'bezier','time1':0.,'time2':0.,'progress1':.2,'progress2':.8})
        hdr=copy.deepcopy(m);hdr['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
        self.assertEqual(preview_position_bezier(hdr,model_request(hdr))['error']['code'],'POSITION_BEZIER_SOURCE_UNSUPPORTED')

    def test_official_sdk_once(self):
        with tempfile.TemporaryDirectory() as temp:
            data=Path(temp);(data/'projects').mkdir(mode=0o700)
            project=fixture();source=data/'projects'/('position-bezier'+SUFFIX)
            source.write_text(json.dumps(project));old=source.read_bytes()
            result=asyncio.run(sdk(data,project,True))
            copy_file=source.with_name(result['projectId']+SUFFIX)
            self.assertEqual(json.loads(copy_file.read_bytes()),position_bezier_copy(project,model_request(project),new_project_id=result['projectId'])['project'])
            self.assertEqual(source.read_bytes(),old)
            self.assertEqual(set(source.parent.iterdir()),{source,copy_file})

if __name__=='__main__':
    if len(sys.argv)==2:
        data=Path(sys.argv[1]);model=json.loads((data/'projects'/('position-bezier'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(data,model))))
    else:unittest.main()
