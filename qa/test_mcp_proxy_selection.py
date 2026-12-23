"""Actual MCP SDK tests for exact private original/proxy projection."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH

TOOL='inspect_approved_proxy_selection'
FLAG='--approve-proxy-selection'


async def sdk(root,pid,aid):
    media=root/'media'
    source=media/(aid+'.mp4')
    proxy=media/(aid+'.proxy.mp4')
    project=root/'projects'/(pid+SUFFIX)
    originals={file:file.read_bytes() for file in (source,proxy,project,media/(aid+'.json'))}
    rev=snapshot_revision(json.loads(originals[project]))
    h0,h1=(hashlib.sha256(originals[f]).hexdigest() for f in (source,proxy))
    base={'project_id':pid,'asset_id':aid,'expected_revision':rev}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,pid,aid,rev,h0,h1)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            out=[]
            for mode in (False,True,False):
                reply=await c.call_tool(TOOL,base|{'proxy_enabled':mode})
                assert not reply.is_error,reply
                result=reply.structured_content
                assert result['selectedSource']==('proxy' if mode else 'original')
                assert result['originalAndProxyShaVerified']
                assert not result['decodesMedia'] and not result['changesPlaybackOrSettings']
                assert h0 not in reply.model_dump_json() and h1 not in reply.model_dump_json()
                out.append(result)
            for req in (base|{'proxy_enabled':1},base|{'proxy_enabled':True,'path':PRIVATE_PATH},
                        base|{'proxy_enabled':True,'asset_id':'other'},base|{'proxy_enabled':True,'expected_revision':'sha256:'+'1'*64}):
                response=await c.call_tool(TOOL,req)
                assert response.is_error,response
                assert PRIVATE_PATH not in response.model_dump_json()
            moved=proxy.with_suffix('.stash')
            proxy.rename(moved)
            try:
                response=await c.call_tool(TOOL,base|{'proxy_enabled':True})
                assert response.is_error,response
            finally:moved.rename(proxy)
            try:
                proxy.write_bytes(originals[proxy][:-1]+bytes([originals[proxy][-1]^1]))
                bad=await c.call_tool(TOOL,base|{'proxy_enabled':True})
                assert bad.is_error and 'PROXY_SELECTION_DIGEST_MISMATCH' in bad.model_dump_json(),bad
            finally:proxy.write_bytes(originals[proxy])
    for file,before in originals.items():assert file.read_bytes()==before
    return out


class ProxySelectionQA(unittest.TestCase):
    def test_actual_sdk_synthetic_mp4(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for folder in ('media','projects'):(root/folder).mkdir(mode=0o700)
            aid,pid='owned','project'
            for name,size,color in ((aid+'.mp4','1280x720','red'),(aid+'.proxy.mp4','320x180','lime')):
                subprocess.run(['/opt/homebrew/bin/ffmpeg','-v','error','-nostdin','-f','lavfi','-i',
                    'color='+color+':s='+size+':r=30:d=0.2','-c:v','libx264','-threads','1','-preset','ultrafast',
                    '-pix_fmt','yuv420p',str(root/'media'/name)],check=True,capture_output=True,timeout=15)
            asset={'id':aid,'type':'video','name':'synthetic.mp4','url':'/media/'+aid,
                   'width':1280,'height':720,'duration':0.2,'hasAudio':False}
            (root/'media'/(aid+'.json')).write_text(json.dumps(asset|{'filename':aid+'.mp4'}))
            p={'version':1,'id':pid,'name':pid,'width':1280,'height':720,'fps':30,
               'tracks':[{'id':'v','name':'Visual','type':'visual'}],'assets':[asset],
               'clips':[{'id':'clip','kind':'video','trackId':'v','assetId':aid,'start':0,'duration':0.2,'sourceIn':0}]}
            (root/'projects'/(pid+SUFFIX)).write_text(json.dumps(p))
            out=asyncio.run(sdk(root,pid,aid))
            self.assertEqual([row['selectedSource'] for row in out],['original','proxy','original'])
            self.assertFalse((root/'mcp-render-output').exists())


if __name__=='__main__':
    if len(sys.argv)==4:print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),*sys.argv[2:]))))
    else:unittest.main()
