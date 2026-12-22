"""Targeted official stdio and native payload proof for an exact added intersection."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_track_alpha_add import preview_track_alpha_add,track_alpha_add_copy
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

PREVIEW='preview_track_alpha_add'
APPLY='apply_approved_track_alpha_add_copy'
NAME='PRIVATE_SYNTHETIC_TRACK_ALPHA'


def fixture():
    return {'id':'track-alpha-source','name':NAME,'version':1,'width':720,'height':720,'fps':24,
            'tracks':[{'id':'v1','type':'visual','name':'Target','muted':False},
                      {'id':'v2','type':'visual','name':'Matte','muted':True}],
            'assets':[{'id':i,'type':'image','duration':5,'name':i+'.png','width':64,'height':64,'hasAudio':False}
                      for i in ('source','mask')],
            'clips':[{'id':i,'kind':'image','assetId':a,'trackId':t,'duration':.25,'start':.125,'sourceIn':0}
                     for i,a,t in (('target','source','v1'),('matte','mask','v2'))]}


def request(model):
    return {'projectId':model['id'],'clipId':'target','trackId':'v1','expectedRevision':snapshot_revision(model),
            'matteClipId':'matte','matteTrackId':'v2'}


async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    req=dict(project_id=model['id'],clip_id='target',track_id='v1',expected_revision=rev,matte_clip_id='matte',matte_track_id='v2')
    if negative:
        for opt in ((),('--enable-track-alpha-add-preview',)):
            async with stdio_client(parameters(root,*opt)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    assert APPLY not in tools and (PREVIEW in tools)==bool(opt)
                    if opt:
                        result=await client.call_tool(PREVIEW,req)
                        assert not result.is_error and result.structured_content['channel']=='alpha'
    flags=('--approve-track-alpha-add-copy',model['id'],'target','v1','matte','v2',rev)
    async with stdio_client(parameters(root,*flags)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=12) as client:
            await client.initialize()
            async def call(args,code=None):
                result=await client.call_tool(APPLY,args)
                raw=result.model_dump_json()
                assert str(root) not in raw and NAME not in raw and 'private-noecho' not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                await call(req|{'matte_clip_id':'different'},'TRACK_ALPHA_ADD_NOT_APPROVED')
                await call(req|{'matte_track_id':True},'INVALID_TRACK_ALPHA_ADD_COPY_ARGUMENTS')
                await call(req|{'channel':'luma','file':'private-noecho'},'INVALID_TRACK_ALPHA_ADD_COPY_ARGUMENTS')
            result=await call(req)
            await call(req,'APPROVAL_ALREADY_USED')
            return result


class TrackAlpha(unittest.TestCase):
    def test_no_prior_masks_cover_or_unmuted_track(self):
        doc=fixture();expected=copy.deepcopy(doc)
        expected['id']='copy';expected['clips'][0]['trackMatte']={'track':'v2','mode':'alpha'}
        self.assertEqual(track_alpha_add_copy(doc,request(doc),new_project_id='copy')['project'],expected)
        for clip_index in (0,1):
            for patch in ({'maskShape':'rectangle'},{'trackMatte':{'track':'v1','mode':'alpha'}},
                          {'maskInvert':True},{'effects':[{'type':'privacyMosaic','enabled':True}]},
                          {'maskFrameEdits':[]},{'scale':.5},{'opacity':.7},{'kind':'video'}):
                broken=copy.deepcopy(doc);broken['clips'][clip_index].update(patch)
                self.assertFalse(preview_track_alpha_add(broken,request(broken))['ok'],patch)
        unmuted=copy.deepcopy(doc);unmuted['tracks'][1]['muted']=False
        self.assertFalse(preview_track_alpha_add(unmuted,request(unmuted))['ok'])
        under=copy.deepcopy(doc);under['clips'].append(under['clips'][0]|{'id':'under'})
        self.assertFalse(preview_track_alpha_add(under,request(under))['ok'])

    def test_official_sdk_once(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'projects').mkdir(mode=0o700)
            model=fixture();source=root/'projects'/(model['id']+SUFFIX)
            source.write_text(json.dumps(model));before=source.read_bytes()
            receipt=asyncio.run(sdk(root,model,True))
            output=source.with_name(receipt['projectId']+SUFFIX)
            self.assertEqual(json.loads(output.read_bytes()),track_alpha_add_copy(model,request(model),new_project_id=receipt['projectId'])['project'])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(set(source.parent.iterdir()),{source,output})


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/('track-alpha-source'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
