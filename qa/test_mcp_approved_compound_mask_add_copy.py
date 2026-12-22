"""Targeted official stdio and native payload proof for an exact added intersection."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_compound_mask_add import native_mask,preview_compound_add,compound_add_copy
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

A=[[62,50,62,32,62,68],[37,83,51,83,23,83],[12,50,12,68,12,32],[37,17,23,17,51,17]]
B=[[v+(26 if i%2==0 else 0) for i,v in enumerate(row)] for row in A]
PATHS=[A,B]
PREVIEW='preview_compound_mask_add'
APPLY='apply_approved_compound_mask_add_copy'
NAME='PRIVATE_SYNTHETIC_COMPOUND_INTERSECTION'


def fixture():
    return {'id':'compound-source','name':NAME,'version':1,'width':720,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Visual'}],
            'assets':[{'id':'source','type':'image','duration':5,'name':'alpha.png','width':720,'height':720,'hasAudio':False}],
            'clips':[{'id':'target','kind':'image','assetId':'source','trackId':'v1','duration':2/30,'start':0,'sourceIn':0}]}


def request(model,paths=PATHS):
    return {'projectId':model['id'],'clipId':'target','trackId':'v1','expectedRevision':snapshot_revision(model),'paths':paths}


async def sdk(root,model,negative=False):
    rev=snapshot_revision(model)
    req=dict(project_id=model['id'],clip_id='target',track_id='v1',expected_revision=rev,paths=PATHS)
    if negative:
        for opt in ((),('--enable-compound-mask-add-preview',)):
            async with stdio_client(parameters(root,*opt)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    assert APPLY not in tools and (PREVIEW in tools)==bool(opt)
                    if opt:
                        result=await client.call_tool(PREVIEW,req)
                        assert not result.is_error and result.structured_content['operation']=='add_compound_intersection'
    flags=('--approve-compound-mask-add-copy',model['id'],'target','v1',json.dumps(PATHS,separators=(',',':')),rev)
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
                await call(req|{'paths':[B,A]},'COMPOUND_MASK_ADD_NOT_APPROVED')
                unusual=copy.deepcopy(PATHS);unusual[0][0][0]=True
                await call(req|{'paths':unusual},'INVALID_COMPOUND_MASK_ADD_COPY_ARGUMENTS')
                await call(req|{'operation':'union','file':'private-noecho'},'INVALID_COMPOUND_MASK_ADD_COPY_ARGUMENTS')
            result=await call(req)
            await call(req,'APPROVAL_ALREADY_USED')
            return result


class Compound(unittest.TestCase):
    def test_no_prior_masks_or_layers(self):
        doc=fixture();expected=copy.deepcopy(doc)
        expected['id']='copy';expected['clips'][0]['maskCompound']=native_mask(PATHS)
        self.assertEqual(compound_add_copy(doc,request(doc),new_project_id='copy')['project'],expected)
        for patch in ({'maskShape':'rectangle'},{'maskCompound':expected['clips'][0]['maskCompound']},
                      {'maskInvert':True},{'maskFeather':.1},{'effects':[{'type':'privacyMosaic','enabled':True}]},
                      {'maskFrameEdits':[]},{'scale':.5},{'opacity':.7},{'kind':'video'}):
            broken=copy.deepcopy(doc);broken['clips'][0].update(patch)
            self.assertFalse(preview_compound_add(broken,request(broken))['ok'],patch)
        layered=copy.deepcopy(doc);layered['clips'].append(layered['clips'][0]|{'id':'under'})
        self.assertFalse(preview_compound_add(layered,request(layered))['ok'])
        self.assertFalse(preview_compound_add(doc,request(doc,[A,A]))['ok'])

    def test_official_sdk_once(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'projects').mkdir(mode=0o700)
            model=fixture();source=root/'projects'/(model['id']+SUFFIX)
            source.write_text(json.dumps(model));before=source.read_bytes()
            receipt=asyncio.run(sdk(root,model,True))
            output=source.with_name(receipt['projectId']+SUFFIX)
            self.assertEqual(json.loads(output.read_bytes()),compound_add_copy(model,request(model),new_project_id=receipt['projectId'])['project'])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(set(source.parent.iterdir()),{source,output})


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/('compound-source'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
