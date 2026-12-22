"""Official stdio SDK test of the source status opt-in."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
except ModuleNotFoundError as exc:
    if exc.name != 'mcp':raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None

from mcp_read_store import snapshot_revision
from mcp_source_status import SourceStatusStore
from qa.test_mcp_readonly import ROOT, SECRET, PRIVATE_PATH, project, write


def asset(ident):
    return {'id':ident,'type':'video','duration':3.0,'width':1280,'height':720,
            'hasAudio':False,'name':SECRET,'url':PRIVATE_PATH}


class SourceStatusTest(unittest.TestCase):
    def test_isolated_sdk_plus_no_media_open(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);data=base/'data';projects=data/'projects';media=data/'media'
            projects.mkdir(parents=True);media.mkdir()
            p=project('sample')
            ids=['good','no-original','file-link','hardlink','wrong-path','bad-metadata']
            p['assets']=[asset(ident) for ident in ids]+[asset('not-on-timeline')]
            p['clips']=[p['clips'][1],p['clips'][2]]
            for i,ident in enumerate(ids+['good']):
                p['clips'].append({'id':f'video{i}','trackId':'v1','kind':'video','start':0,
                                   'duration':.5,'sourceIn':0,'assetId':ident})
            p['clips'].append({'id':'invalid-src','trackId':'v1','kind':'video','start':0,
                               'duration':.5,'sourceIn':0,'assetId':'../other.mov'})
            saved=write(projects,'sample',p);rev=snapshot_revision(p)
            for ident in ids:
                row=asset(ident)|{'filename':ident+'.mov'}
                if ident=='wrong-path':row['filename']=PRIVATE_PATH
                if ident=='bad-metadata':row['width']=10
                (media/(ident+'.json')).write_text(json.dumps(row))
            (media/'good.mov').write_bytes(b'this file must not be opened')
            (media/'bad-metadata.mov').write_bytes(b'invalid metadata despite present file')
            (media/'no-original.proxy.mp4').write_bytes(b'not an original')
            outside=base/'private-movie.mov';outside.write_bytes(b'must not be followed')
            (media/'file-link.mov').symlink_to(outside)
            os.link(outside, media/'hardlink.mov')
            cap=project('cap')|{'assets':[],'clips':[{'id':f'id{i}','trackId':'v1','kind':'video',
                  'start':0,'duration':.5,'sourceIn':0,'assetId':f'a{i}'} for i in range(33)]}
            write(projects,'cap',cap)
            originals={f:f.read_bytes() for f in (saved,outside)}
            before=sorted(map(str,data.rglob('*')))
            expected={'schemaVersion':1,'projectId':'sample','revision':rev,
                      'referencedOriginalCount':6,'availableOriginalCount':1,'unavailableOriginalCount':5,
                      'mediaClipCount':9,'availableMediaClipCount':2,'unavailableMediaClipCount':7}
            store=SourceStatusStore(data)
            real_open=os.open
            def guard(path,*args,**kwargs):
                self.assertTrue(str(path).endswith('.json'),path)
                return real_open(path,*args,**kwargs)
            try:
                with mock.patch('os.open', side_effect=guard):
                    self.assertEqual(store.get_timeline_source_status('sample',rev),expected)
            finally:store.close()

            args=StdioServerParameters(command=sys.executable,
                args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data),'--enable-source-status'])
            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='get_timeline_source_status')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(parameters,error=None):
                            result=await client.call_tool(tool.name,parameters)
                            wire=result.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'good.mov','no-original',str(base)):
                                self.assertNotIn(private,wire)
                            if error is None:
                                self.assertFalse(result.is_error,result)
                                self.assertEqual(result.structured_content,expected)
                            else:
                                self.assertTrue(result.is_error,result)
                                self.assertIn(error,wire)
                        params={'project_id':'sample','expected_revision':rev}
                        await call(params)
                        await call(params|{'path':PRIVATE_PATH},'INVALID_SOURCE_STATUS_ARGUMENTS')
                        await call(params|{'expected_revision':'sha256:'+'0'*64},'REVISION_MISMATCH')
                        await call({'project_id':'cap','expected_revision':snapshot_revision(cap)},'SOURCE_STATUS_LIMIT')
            asyncio.run(run())
            self.assertEqual(before,sorted(map(str,data.rglob('*'))))
            for f,body in originals.items():self.assertEqual(f.read_bytes(),body)
