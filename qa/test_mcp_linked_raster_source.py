"""Official SDK linked PNG replacement, restore, and exact registered target proof."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_solid_fill_color import _png
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_linked_raster_source'
APPLY='apply_approved_linked_raster_source_copy'


def request(root,project,target):
    clip=project['clips'][0]
    return dict(project_id=project['id'],clip_id=clip['id'],track_id=clip['trackId'],target_asset_id=target,
                target_sha256=sha256((root/'media'/(target+'.png')).read_bytes()).hexdigest(),
                expected_revision=snapshot_revision(project))


class LinkedRasterSourceQA(unittest.TestCase):
    def test_official_sdk_exact_compatible_png_restore_and_negative_proofs(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';media=root/'media'
        for folder in (projects,media):folder.mkdir(mode=0o700)
        assets=[];asset_bytes={}
        for aid,width,color in [('original',320,'#c85064'),('change',320,'#1291d5'),('bad-size',160,'#553311')]:
            asset={'id':aid,'type':'image','name':SECRET+PRIVATE_PATH,'width':width,'height':180,'hasAudio':False,'duration':5.0}
            assets.append(asset)
            png=media/(aid+'.png');side=media/(aid+'.json')
            png.write_bytes(_png(width,180,color));side.write_text(json.dumps(asset|{'filename':aid+'.png'}))
            asset_bytes[png]=png.read_bytes();asset_bytes[side]=side.read_bytes()
        doc={'id':'fixture','name':PRIVATE_PATH,'version':1,'width':1280,'height':720,'fps':30,'assets':assets,
             'tracks':[{'id':'v1','type':'visual'}],'clips':[{'id':'still','kind':'image','trackId':'v1',
              'assetId':'change','sourceIn':0,'start':0,'duration':1,'scale':.85,'rotation':4,'opacity':.93,
              'linkedSource':{'version':1,'originalId':'original'},'effects':[{'type':'posterize','enabled':True,'levels':7}]}]}
        source=write(projects,doc['id'],doc);original=source.read_bytes()
        async def run():
            args=request(root,doc,'original')
            async with stdio_client(parameters(root,'--enable-linked-raster-source-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertTrue(r.structured_content['restoresOriginal'])
                    self.assertFalse(r.structured_content['filesVerified'])
                    for patch,code in (({'target_asset_id':'bad-size'},'LINKED_RASTER_UNAVAILABLE'),
                            ({'target_asset_id':'change'},'LINKED_RASTER_NO_CHANGE'),
                            ({'filename':PRIVATE_PATH},'INVALID_LINKED_RASTER_PREVIEW_ARGUMENTS')):
                        r=await c.call_tool(PREVIEW,args|patch);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
            async with stdio_client(parameters(root,'--approve-linked-raster-source-copy',*args.values())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    async def reject(patch,code):
                        r=await c.call_tool(APPLY,args|patch);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    await reject({'target_asset_id':'change'},'LINKED_RASTER_NOT_APPROVED')
                    source.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');source.write_bytes(original)
                    png=media/'original.png'
                    png.write_bytes(_png(320,180,'#c85165'))
                    await reject({},'LINKED_RASTER_DIGEST_MISMATCH')
                    png.write_bytes(asset_bytes[png])
                    side=media/'original.json'
                    side.write_text(json.dumps(assets[0]|{'filename':'original.png','sourceColor':{'color_space':'changed'}}))
                    await reject({},'LINKED_RASTER_METADATA_MISMATCH')
                    side.write_bytes(asset_bytes[side])
                    self.assertEqual(list(projects.iterdir()),[source])
                    reply=await c.call_tool(APPLY,args);self.assertFalse(reply.is_error,reply)
                    result=reply.structured_content
                    self.assertTrue(result['filesVerified']);self.assertTrue(result['restoresOriginal'])
                    for secret in (SECRET,PRIVATE_PATH,args['target_sha256'],str(root)):
                        self.assertNotIn(secret,reply.model_dump_json())
                    copy=projects/(result['projectId']+SUFFIX)
                    expected=json.loads(original);expected['id']=result['projectId'];expected['clips'][0]['assetId']='original'
                    self.assertEqual(json.loads(copy.read_bytes()),expected)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(source.read_bytes(),original)
        for f,data in asset_bytes.items():self.assertEqual(f.read_bytes(),data)


if __name__=='__main__':
    import sys
    if len(sys.argv)==5 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2]);src=sys.argv[3];target=sys.argv[4]
        doc=json.loads((root/'projects'/(src+SUFFIX)).read_bytes())
        args=request(root,doc,target)
        async def publish():
            async with stdio_client(parameters(root,'--approve-linked-raster-source-copy',*args.values())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    reply=await c.call_tool(APPLY,args)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
