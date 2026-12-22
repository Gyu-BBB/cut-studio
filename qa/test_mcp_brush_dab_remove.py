"""Official SDK smoke on isolated, non-overlapping synthetic transparent brush artwork."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from mcp_brush_dab_remove import _without_dab
from native_tone import decode,encode
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

PREVIEW='preview_brush_dab_remove'
APPLY='apply_approved_brush_dab_remove_copy'


def request(doc,digest):
    c=doc['clips'][0]
    return dict(project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],stroke_number=1,
                source_sha256=digest,expected_revision=snapshot_revision(doc))


def flags(a):
    return ('--approve-brush-dab-remove-copy',a['project_id'],a['clip_id'],a['track_id'],
            str(a['stroke_number']),a['source_sha256'],a['expected_revision'])


class BrushDabQA(unittest.TestCase):
    def test_rejects_pixels_outside_artwork(self):
        raw=bytearray(8*8*4)
        for i in (0,4*(7*8+7),4*(4*8+4)):raw[i:i+4]=b'\xff'*4
        with self.assertRaisesRegex(ReadFault,'BRUSH_DAB_RASTER_MISMATCH'):
            _without_dab(bytes(raw),8,[(0,0,2,2),(6,6,8,8)],0)


    def test_official_sdk_privacy_and_strict_approval(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';media=root/'media'
        for folder in (projects,media):folder.mkdir(mode=0o700)
        w,h=64,64
        pixels=bytearray(w*h*4)
        first=4*(16*w+16);second=4*(48*w+48)
        pixels[first:first+4]=b'\xff\x00\x00\xff'
        pixels[second:second+4]=b'\x00\x00\xff\xff'
        raw=encode(w,h,None,pixels)
        raster=media/'paint.png';raster.write_bytes(raw)
        asset=dict(id='paint',name=PRIVATE_PATH,type='image',width=w,height=h,duration=5,hasAudio=False)
        side=media/'paint.json';side.write_text(json.dumps(asset|{'filename':raster.name}));original_side=side.read_bytes()
        brush={'version':1,'width':w,'height':h,'strokes':[
            dict(erase=False,width=6,color=color,points=[[x,x,1]],
                 tip=dict(curve='linear',hardness=1,texture='smooth',spacing=.15))
            for x,color in ((16,'#ff0000'),(48,'#0000ff'))]}
        doc={'id':'fixture','version':1,'width':1280,'height':720,'fps':30,'assets':[asset],'name':PRIVATE_PATH,
             'tracks':[{'id':'v1','type':'visual'}],'clips':[{'id':'still','kind':'image','assetId':'paint','trackId':'v1',
              'start':0,'duration':1,'sourceIn':0,'brushDocument':brush}]}
        f=write(projects,'fixture',doc);unchanged=f.read_bytes()
        digest=sha256(raw).hexdigest()
        async def run():
            args=request(doc,digest)
            async with stdio_client(parameters(root,'--enable-brush-dab-remove-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertFalse(r.structured_content['filesVerified'])
                    r=await c.call_tool(PREVIEW,args|{'path':PRIVATE_PATH});self.assertTrue(r.is_error,r)
                    self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    brush['strokes'][1]['points']=[[17,17,1]]
                    f.write_text(json.dumps(doc))
                    overlap=await c.call_tool(PREVIEW,request(doc,digest))
                    self.assertIn('BRUSH_DAB_OVERLAP_UNSUPPORTED',overlap.model_dump_json())
                    brush['strokes'][1]['points']=[[48,48,1]];f.write_bytes(unchanged)
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        r=await c.call_tool(APPLY,args|extra);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
                    await reject({'stroke_number':2},'BRUSH_DAB_NOT_APPROVED')
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(unchanged)
                    raster.write_bytes(raw+b'\x00')
                    await reject({},'BRUSH_DAB_SOURCE_DIGEST_MISMATCH');raster.write_bytes(raw)
                    self.assertEqual(list(projects.iterdir()),[f])
                    reply=await c.call_tool(APPLY,args);self.assertFalse(reply.is_error,reply)
                    r=reply.structured_content
                    self.assertTrue(r['filesVerified'])
                    for forbidden in (PRIVATE_PATH,digest,str(root),'#ff0000'):
                        self.assertNotIn(forbidden,reply.model_dump_json())
                    edited=json.loads((projects/(r['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(edited['clips'][0]['brushDocument'],brush|{'strokes':brush['strokes'][1:]})
                    actual=decode((media/(edited['clips'][0]['assetId']+'.png')).read_bytes())[3]
                    pixels[first:first+4]=b'\x00'*4
                    self.assertEqual(actual,pixels)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),unchanged)
        self.assertEqual(raster.read_bytes(),raw);self.assertEqual(side.read_bytes(),original_side)


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/(sys.argv[3]+SUFFIX)).read_bytes())
        aid=doc['clips'][0]['assetId']
        args=request(doc,sha256((root/'media'/(aid+'.png')).read_bytes()).hexdigest())
        async def publish():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    reply=await c.call_tool(APPLY,args)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
