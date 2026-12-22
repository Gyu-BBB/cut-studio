"""Official MCP and layered PSD structural check for scoped native output."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from native_tone import encode
import psd_layers
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

PREVIEW='preview_still_psd_export'
APPLY='apply_approved_still_psd_export'


def request(doc,media,frame=0):
    clips={c['trackId']:c for c in doc['clips']}
    order=[clips[t['id']]['assetId'] for t in doc['tracks'] if t['id'] in clips]
    return dict(project_id=doc['id'],frame=frame,source_sha256=[sha256((media/(aid+'.png')).read_bytes()).hexdigest() for aid in order],
                expected_revision=snapshot_revision(doc))


def flags(a):
    return ('--approve-still-psd-export',a['project_id'],str(a['frame']),json.dumps(a['source_sha256']),a['expected_revision'])


class StillPsdExportQA(unittest.TestCase):
    def test_official_exact_private_output_and_no_content_disclosure(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';media=root/'media';output=root/'mcp-render-output'
        for d in (projects,media,output):d.mkdir(mode=0o700)
        assets=[];originals={}
        for aid,w,h,pixel in [('red',160,90,b'\xff\x00\x00\xff'),('blue',80,90,b'\x00\x00\xff\xff')]:
            asset=dict(id=aid,name=PRIVATE_PATH,type='image',width=w,height=h,duration=5,hasAudio=False,url='/media/'+aid)
            assets.append(asset)
            originals[media/(aid+'.png')]=encode(w,h,None,pixel*(w*h))
            originals[media/(aid+'.json')]=json.dumps(asset|{'filename':aid+'.png'}).encode()
        for f,raw in originals.items():f.write_bytes(raw)
        tracks=[dict(id=id,name=name,type='visual') for id,name in [('v1','Lower'),('v2','상단')]]
        clips=[dict(id='c'+str(i),assetId=a['id'],kind='image',trackId=t['id'],x=x,y=.5,scale=.125,start=0,duration=.5)
               for i,(a,t,x) in enumerate(zip(assets,tracks,(.375,.4375)))]
        doc=dict(id='psd-fixture',version=1,name=PRIVATE_PATH,width=1280,height=720,fps=24,tracks=tracks,clips=clips,assets=assets)
        f=write(projects,doc['id'],doc);originals[f]=f.read_bytes();args=request(doc,media,frame=1)
        async def run():
            async with stdio_client(parameters(root,'--enable-still-psd-export-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    for extra,code in (({'frame':15},'STILL_PSD_PROJECT_FRAME_UNSUPPORTED'),
                                       ({'source_sha256':['0'*64]},'STILL_PSD_UNSUPPORTED_LAYER_COUNT'),
                                       ({'path':PRIVATE_PATH},'INVALID_STILL_PSD_ARGUMENTS')):
                        r=await c.call_tool(PREVIEW,args|extra);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    clips[0]['frei0rStillInvert']=True;f.write_text(json.dumps(doc))
                    r=await c.call_tool(PREVIEW,request(doc,media,frame=1));self.assertIn('STILL_PSD_SCOPE_UNSUPPORTED',r.model_dump_json())
                    del clips[0]['frei0rStillInvert'];f.write_bytes(originals[f])
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        r=await c.call_tool(APPLY,args|extra);self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
                    await reject({'frame':2},'STILL_PSD_NOT_APPROVED')
                    await reject({'source_sha256':list(reversed(args['source_sha256']))},'STILL_PSD_NOT_APPROVED')
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(originals[f])
                    red=media/'red.png';red.write_bytes(originals[red]+b'\x00')
                    await reject({},'STILL_PSD_SOURCE_DIGEST_MISMATCH');red.write_bytes(originals[red])
                    self.assertFalse(list(output.iterdir()))
                    r=await c.call_tool(APPLY,args);self.assertFalse(r.is_error,r)
                    for secret in (PRIVATE_PATH,'Lower','상단',str(output),*args['source_sha256']):
                        self.assertNotIn(secret,r.model_dump_json())
                    p=output/(r.structured_content['exportId']+'.psd')
                    self.assertEqual(list(output.iterdir()),[p]);self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)
                    inspect(p,root)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        for f,raw in originals.items():self.assertEqual(f.read_bytes(),raw)


def inspect(file,root):
    layers=psd_layers.rasterize(file.read_bytes(),root,2)
    result=[[l['name'],list(l['bounds']),l['opacity'],l['visible']] for l in layers]
    assert result==[['Lower',[400,315,160,90],255,True],['상단',[520,315,80,90],255,True]],result
    for layer,(left,top,w,h),rgba in zip(layers,(row[1] for row in result),(b'\xff\x00\x00\xff',b'\x00\x00\xff\xff')):
        # Decode the independently materialized per-layer PNG, including hidden
        # red source pixels where the upper layer covers the flat composite.
        raw=subprocess.check_output(['/opt/homebrew/bin/ffmpeg','-v','error','-threads','1','-i',str(layer['path']),
            '-vf',f'crop={w}:{h}:{left}:{top}','-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],timeout=8)
        assert raw==rgba*(w*h)
    return result


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-export':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/('psd-fixture'+SUFFIX)).read_bytes());args=request(doc,root/'media')
        async def run():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();r=await c.call_tool(APPLY,args);assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(run())
    elif len(sys.argv)==3 and sys.argv[1]=='--inspect':
        with tempfile.TemporaryDirectory() as td:print(json.dumps(inspect(Path(sys.argv[2]),Path(td))))
    else:unittest.main()
