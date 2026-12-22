"""Targeted official SDK for exact clone stamp of verified geometric artwork."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from mcp_stamp_clone import _artwork_clone
from native_tone import decode,encode
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

PREVIEW='preview_stamp_clone'
APPLY='apply_approved_stamp_clone_copy'
W,H=320,180
BASE=bytes([0,85,187,255]);COLOR=bytes([224,16,80,255])


def pixels():
    p=bytearray(BASE*(W*H))
    for y in range(62,118):
        start=4*(y*W+52)
        p[start:start+4*56]=COLOR*56
    return p


def request(d,media):
    c=d['clips'][0]
    return dict(project_id=d['id'],clip_id=c['id'],track_id=c['trackId'],source_x=80,source_y=90,target_x=240,target_y=90,
                radius=16,source_sha256=sha256((media/(c['assetId']+'.png')).read_bytes()).hexdigest(),expected_revision=snapshot_revision(d))


def flags(a):
    return ('--approve-stamp-clone-copy',a['project_id'],a['clip_id'],a['track_id'],
            *(str(a[k]) for k in ('source_x','source_y','target_x','target_y','radius')),a['source_sha256'],a['expected_revision'])


class StampCloneQA(unittest.TestCase):
    def test_no_arbitrary_content_or_overwriting_accent(self):
        for where,value in [((0,4),b'\xff\xff\xff\xff'),((240,90),COLOR),((60,70),BASE)]:
            p=pixels();i=4*(where[0]+where[1]*W);p[i:i+4]=value
            with self.assertRaisesRegex(ReadFault,'STAMP_CLONE_ARTWORK_ONLY'):_artwork_clone(W,H,p,(80,90),(240,90),16)

    def test_exact_approval_geometry_and_private_copy(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';media=root/'media'
        for folder in (projects,media):folder.mkdir(mode=0o700)
        raw=encode(W,H,None,pixels())
        asset=dict(id='art',name=PRIVATE_PATH,type='image',width=W,height=H,duration=5,hasAudio=False,url='/media/art')
        original_media={media/'art.png':raw,media/'art.json':json.dumps(asset|{'filename':'art.png'}).encode()}
        for f,data in original_media.items():f.write_bytes(data)
        doc=dict(id='stamp-fixture',version=1,width=1280,height=720,fps=30,name=PRIVATE_PATH,assets=[asset],
          tracks=[{'id':'v1','type':'visual'}],clips=[dict(id='still',kind='image',assetId='art',trackId='v1',start=0,duration=1,sourceIn=0)])
        f=write(projects,doc['id'],doc);unchanged=f.read_bytes();args=request(doc,media)
        async def run():
            async with stdio_client(parameters(root,'--enable-stamp-clone-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertFalse(r.structured_content['filesVerified'])
                    r=await c.call_tool(PREVIEW,args|{'target_x':81})
                    self.assertTrue(r.is_error,r);self.assertIn('STAMP_CLONE_OVERLAPPING_POINTS',r.model_dump_json())
                    r=await c.call_tool(PREVIEW,args|{'path':PRIVATE_PATH})
                    self.assertTrue(r.is_error,r);self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        r=await c.call_tool(APPLY,args|extra);self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
                    await reject({'target_x':241},'STAMP_CLONE_NOT_APPROVED')
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(unchanged)
                    raster=media/'art.png';raster.write_bytes(raw+b'\x00');await reject({},'STAMP_CLONE_SOURCE_DIGEST_MISMATCH');raster.write_bytes(raw)
                    self.assertEqual(list(projects.iterdir()),[f])
                    r=await c.call_tool(APPLY,args);self.assertFalse(r.is_error,r)
                    for secret in (PRIVATE_PATH,args['source_sha256'],str(root)):self.assertNotIn(secret,r.model_dump_json())
                    result=r.structured_content
                    edited=json.loads((projects/(result['projectId']+SUFFIX)).read_bytes())
                    clip=edited['clips'][0];d=clip['stampDocument'];self.assertEqual(d['version'],4)
                    self.assertEqual(d['operations'],[dict(source=[80,90],target=[240,90],radius=16,mode='clone',enabled=True)])
                    self.assertTrue(d['layer']['visible'])
                    self.assertEqual(d['originalId'],'art');self.assertEqual(edited['assets'][0],asset)
                    actual=decode((media/(clip['assetId']+'.png')).read_bytes())[3]
                    p=pixels()
                    for y in range(74,107):
                        for x in range(224,257):
                            if (y-90)**2+(x-240)**2<=256:p[4*(y*W+x):4*(y*W+x)+4]=COLOR
                    self.assertEqual(actual,p)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),unchanged)
        for a,body in original_media.items():self.assertEqual(a.read_bytes(),body)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/('stamp-fixture'+SUFFIX)).read_bytes());args=request(doc,root/'media')
        async def publish():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();r=await c.call_tool(APPLY,args);assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(publish())
    else:unittest.main()
