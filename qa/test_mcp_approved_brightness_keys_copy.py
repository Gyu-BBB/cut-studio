"""Official SDK scope and native linear endpoint persistence."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from brightness_keys_edit import preview_brightness_keys,brightness_keys_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

PREVIEW='preview_brightness_keys'
APPLY='apply_approved_brightness_keys_copy'
NAME='PRIVATE_SYNTHETIC_BRIGHTNESS_KEYS'
KEYS=[{"t":0,"v":-.2,"ease":"linear"},{"t":1,"v":.3,"ease":"linear"}]

def fixture():
    return {'id':'brightness-keys','name':NAME,'version':1,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':'src','type':'image','duration':5,'name':'shape.png','width':32,'height':32,'hasAudio':False}],
            'clips':[{'id':'target','kind':'image','trackId':'v1','assetId':'src','sourceIn':0,'start':0,'duration':.6,'scale':.16}]}

def model_request(model):
    return dict(projectId=model['id'],clipId='target',trackId='v1',expectedRevision=snapshot_revision(model),
                startBrightnessPercent=-20,endBrightnessPercent=30)

async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    request=dict(project_id=model['id'],clip_id='target',track_id='v1',expected_revision=rev,
                 start_brightness_percent=-20,end_brightness_percent=30)
    if negative:
        for flags in ((),('--enable-brightness-keys-preview',)):
            async with stdio_client(parameters(root,*flags)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={tool.name:tool for tool in (await client.list_tools()).tools}
                    assert APPLY not in tools and (PREVIEW in tools)==bool(flags)
                    if flags:
                        assert tools[PREVIEW].annotations.read_only_hint
                        result=await client.call_tool(PREVIEW,request)
                        assert not result.is_error and result.structured_content['durationFrames']==18,result
    async with stdio_client(parameters(root,'--approve-brightness-keys-copy',model['id'],'target','v1','-20','30',rev)) as (r,w):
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
                await call(request|{'end_brightness_percent':31},'BRIGHTNESS_KEYS_NOT_APPROVED')
                await call(request|{'end_brightness_percent':True},'INVALID_BRIGHTNESS_KEYS_COPY_ARGUMENTS')
                await call(request|{'start_brightness_percent':-51},'INVALID_BRIGHTNESS_KEYS_COPY_ARGUMENTS')
                await call(request|{'extra':'private-noecho'},'INVALID_BRIGHTNESS_KEYS_COPY_ARGUMENTS')
            output=await call(request)
            await call(request,'APPROVAL_ALREADY_USED')
            return output

class BrightnessKeys(unittest.TestCase):
    def test_native_model_and_scope(self):
        m=fixture()
        result=brightness_keys_copy(m,model_request(m),new_project_id='different')
        expected=copy.deepcopy(m);expected['id']='different';expected['clips'][0]['transformKeys']={'brightness':KEYS}
        self.assertEqual(result['project'],expected)
        for edits in ({'effects':[{'type':'privacyMosaic','enabled':True}]},{'motionKeys':KEYS},{'transformKeys':{'scale':[{'t':0,'v':1}]}},{'x':.2},
                      {'duration':3},{'endX':.7},{'kind':'video'},{'sourceIn':1}):
            changed=copy.deepcopy(m);changed['clips'][0].update(edits)
            self.assertFalse(preview_brightness_keys(changed,model_request(changed))['ok'],edits)
        layered=copy.deepcopy(m);layered['tracks'].append({'id':'low','type':'visual'})
        layered['clips'].insert(0,{'id':'privacy-underlay','kind':'image','trackId':'low','assetId':'src','sourceIn':0,'start':0,'duration':.6})
        self.assertFalse(preview_brightness_keys(layered,model_request(layered))['ok'])
        faded=copy.deepcopy(m);faded['clips'][0]['opacity']=.5
        self.assertFalse(preview_brightness_keys(faded,model_request(faded))['ok'])
        self.assertFalse(preview_brightness_keys(m,model_request(m)|{'endBrightnessPercent':-20})['ok'])

    def test_official_sdk_once(self):
        with tempfile.TemporaryDirectory() as temp:
            data=Path(temp);(data/'projects').mkdir(mode=0o700)
            project=fixture();source=data/'projects'/('brightness-keys'+SUFFIX)
            source.write_text(json.dumps(project));old=source.read_bytes()
            result=asyncio.run(sdk(data,project,True))
            copy_file=source.with_name(result['projectId']+SUFFIX)
            self.assertEqual(json.loads(copy_file.read_bytes()),brightness_keys_copy(project,model_request(project),new_project_id=result['projectId'])['project'])
            self.assertEqual(source.read_bytes(),old)
            self.assertEqual(set(source.parent.iterdir()),{source,copy_file})

if __name__=='__main__':
    if len(sys.argv)==2:
        data=Path(sys.argv[1]);model=json.loads((data/'projects'/('brightness-keys'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(data,model))))
    else:unittest.main()
