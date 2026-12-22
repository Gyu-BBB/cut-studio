"""Official SDK safe same-coverage native rectangle recolor."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_region_rectangle_fill import _recolor
from native_tone import decode,encode
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_region_rectangle_fill'
APPLY='apply_approved_region_rectangle_fill_copy'
BOUNDS={'x':2500,'y':2500,'width':5000,'height':5000}
NEW='#21a870'
OLD='#cf3722'


def request(doc,digest):
    c=doc['clips'][0]
    return dict(project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],bounds=BOUNDS,color_hex=NEW,
                source_sha256=digest,expected_revision=snapshot_revision(doc))


def flags(args):
    return ('--approve-region-rectangle-fill-copy',args['project_id'],args['clip_id'],args['track_id'],
            json.dumps(args['bounds']),args['color_hex'],args['source_sha256'],args['expected_revision'])


class RegionRectQA(unittest.TestCase):
    def test_official_approval_and_current_raster_equivalence(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';media=root/'media'
        for folder in (projects,media):folder.mkdir(mode=0o700)
        w,h=320,180
        original=bytes([80,90,100,255])*(w*h)
        pixels={aid:encode(w,h,None,p) for aid,p in [('base',original),('covered',_recolor(w,h,original,BOUNDS,OLD))]}
        assets=[]
        for aid,raw in pixels.items():
            asset=dict(id=aid,name=SECRET+PRIVATE_PATH,type='image',width=w,height=h,duration=5,hasAudio=False)
            assets.append(asset)
            (media/(aid+'.png')).write_bytes(raw)
            (media/(aid+'.json')).write_text(json.dumps(asset|{'filename':aid+'.png'}))
        doc={'id':'fixture','version':1,'width':1280,'height':720,'fps':30,'assets':assets,'name':PRIVATE_PATH,
             'tracks':[{'id':'v1','type':'visual'}],'clips':[{'id':'still','kind':'image','assetId':'covered','trackId':'v1',
              'start':0,'duration':1,'sourceIn':0,'regionDocument':{'version':1,'mode':'rectangle','color':OLD,
              'originalId':'base','bounds':[.25,.25,.5,.5],'invert':False,'vertices':[]}}]}
        f=write(projects,'fixture',doc);unchanged=f.read_bytes()
        digest=sha256(pixels['base']).hexdigest()
        async def run():
            args=request(doc,digest)
            async with stdio_client(parameters(root,'--enable-region-rectangle-fill-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertFalse(r.structured_content['filesVerified'])
                    for field,code in (({'bounds':BOUNDS|{'x':1250}},'REGION_RECT_BOUNDS_CANNOT_CHANGE'),
                        ({'color_hex':OLD},'REGION_RECT_NO_CHANGE'),({'path':PRIVATE_PATH},'INVALID_REGION_RECT_PREVIEW_ARGUMENTS')):
                        r=await c.call_tool(PREVIEW,args|field);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        r=await c.call_tool(APPLY,args|extra);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
                    await reject({'color_hex':'#21a871'},'REGION_RECT_NOT_APPROVED')
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(unchanged)
                    base=media/'base.png'
                    base.write_bytes(encode(w,h,None,bytes([80,91,102,255])*(w*h)))
                    await reject({},'REGION_RECT_SOURCE_DIGEST_MISMATCH');base.write_bytes(pixels['base'])
                    covered=media/'covered.png';covered.write_bytes(pixels['base'])
                    await reject({},'REGION_RECT_RASTER_MISMATCH');covered.write_bytes(pixels['covered'])
                    self.assertEqual(list(projects.iterdir()),[f])
                    reply=await c.call_tool(APPLY,args);self.assertFalse(reply.is_error,reply)
                    r=reply.structured_content
                    self.assertTrue(r['filesVerified'])
                    for forbidden in (SECRET,PRIVATE_PATH,digest,str(root)):
                        self.assertNotIn(forbidden,reply.model_dump_json())
                    edited=json.loads((projects/(r['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(edited['clips'][0]['regionDocument'],doc['clips'][0]['regionDocument']|{'color':NEW})
                    self.assertEqual(edited['assets'][0],assets[0])
                    actual=decode((media/(edited['clips'][0]['assetId']+'.png')).read_bytes())[3]
                    self.assertEqual(actual,_recolor(w,h,original,BOUNDS,NEW))
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),unchanged)
        for aid,raw in pixels.items():self.assertEqual((media/(aid+'.png')).read_bytes(),raw)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'region-original.cutstudio.json').read_bytes())
        aid=doc['clips'][0]['regionDocument']['originalId']
        args=request(doc,sha256((root/'media'/(aid+'.png')).read_bytes()).hexdigest())
        async def publish():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    reply=await c.call_tool(APPLY,args)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
