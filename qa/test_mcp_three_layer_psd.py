import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from hashlib import sha256
import stat
from native_tone import encode
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write
from test_mcp_still_psd_export import request
import psd_layers

FLAG='--approve-three-layer-psd'
PREVIEW='preview_approved_three_layer_psd'
TOOL='export_approved_three_layer_psd'
async def sdk(root,doc,negative=False):
    a=request(doc,root/'media')
    async with stdio_client(parameters(root,FLAG,a['project_id'],str(a['frame']),json.dumps(a['source_sha256']),a['expected_revision'])) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[PREVIEW].annotations.read_only_hint and not tools[TOOL].annotations.read_only_hint
            pre=await c.call_tool(PREVIEW,a);assert not pre.is_error,pre
            if negative:
                for req,code in [(a|{'frame':1},'STILL_PSD_NOT_APPROVED'),(a|{'source_sha256':a['source_sha256'][:2]},'INVALID_THREE_PSD_ARGUMENTS'),
                                 (a|{'path':PRIVATE_PATH},'INVALID_THREE_PSD_ARGUMENTS')]:
                    x=await c.call_tool(TOOL,req);assert x.is_error and code in x.model_dump_json(),x
                asset=root/'media'/(doc['assets'][0]['id']+'.png');before=asset.read_bytes()
                asset.write_bytes(before+b'\x00')
                x=await c.call_tool(TOOL,a);assert x.is_error and 'THREE_PSD_SOURCE_DIGEST_MISMATCH' in x.model_dump_json(),x
                asset.write_bytes(before)
                project=root/'projects'/(doc['id']+SUFFIX);raw=project.read_bytes()
                project.write_text(json.dumps(doc|{'name':'stale'}));x=await c.call_tool(TOOL,a)
                assert x.is_error and 'REVISION_MISMATCH' in x.model_dump_json(),x;project.write_bytes(raw)
                assert not list((root/'mcp-render-output').iterdir())
            x=await c.call_tool(TOOL,a);assert not x.is_error,x
            assert PRIVATE_PATH not in x.model_dump_json() and all(d not in x.model_dump_json() for d in a['source_sha256'])
            if negative:
                y=await c.call_tool(TOOL,a);assert y.is_error and 'APPROVAL_ALREADY_USED' in y.model_dump_json()
            return x.structured_content

class ThreeLayerPSD(unittest.TestCase):
    def test_official_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for d in ('projects','media','mcp-render-output'):(root/d).mkdir(mode=0o700)
            assets=[];clips=[];tracks=[];originals={}
            for i,(w,h,rgb) in enumerate([(1280,720,b'\xff\x00\x00'),(1280,720,b'\x00\xff\x00'),(160,90,b'\x00\x00\xff')]):
                aid='image'+str(i);asset=dict(id=aid,name=PRIVATE_PATH+'.png',type='image',width=w,height=h,duration=5,hasAudio=False,url='/media/'+aid)
                assets.append(asset);t='v'+str(i);tracks.append(dict(id=t,type='visual',name=t))
                clips.append(dict(id='c'+str(i),assetId=aid,trackId=t,kind='image',start=0,duration=1,opacity=[1,.5,.75][i],scale=1 if i<2 else .125))
                f=root/'media'/(aid+'.png');f.write_bytes(encode(w,h,None,(rgb+b'\xff')*(w*h)));originals[f]=f.read_bytes()
                side=root/'media'/(aid+'.json');side.write_text(json.dumps(asset|{'filename':f.name}));originals[side]=side.read_bytes()
            doc=dict(id='fixture',version=1,name=PRIVATE_PATH,width=1280,height=720,fps=30,assets=assets,tracks=tracks,clips=clips)
            f=write(root/'projects','fixture',doc);originals[f]=f.read_bytes()
            result=asyncio.run(sdk(root,doc,True));self.assertEqual(result['layerCount'],3)
            out=root/'mcp-render-output'/(result['exportId']+'.psd')
            self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            records=psd_layers.rasterize(out.read_bytes(),root,3,preserve_opacity=True)
            self.assertEqual([(r['name'],r['opacity'],r['visible']) for r in records],[('v0',255,True),('v1',128,True),('v2',255,True)])
            for p,b in originals.items():self.assertEqual(p.read_bytes(),b)

def inspect(file):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);records=psd_layers.rasterize(Path(file).read_bytes(),root,3,preserve_opacity=True)
        return [dict(name=r['name'],bounds=list(r['bounds']),opacity=r['opacity'],visible=r['visible'],
                     digest=sha256(Path(r['path']).read_bytes()).hexdigest()) for r in records]

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/(sys.argv[3]+SUFFIX)).read_bytes());print(json.dumps(asyncio.run(sdk(root,doc))))
    elif len(sys.argv)==3 and sys.argv[1]=='--inspect':
        print(json.dumps(inspect(sys.argv[2])))
    else:unittest.main()
