"""Actual SDK status with no media, plus explicit simulated publisher proof."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_mcp_approved_render import cli, STATUS
from test_mcp_readonly import ClientSession, stdio_client, SECRET, PRIVATE_PATH
from mcp_approved_render import ApprovedRangeRenderStore
from mcp_read_store import ReadFault, snapshot_revision


class RenderStatusTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        for sub in ('projects','media','mcp-render-output'):
            (self.root/sub).mkdir(mode=0o700)
        self.asset={'id':'synthetic-source','type':'video','width':1280,'height':720,
                    'duration':1,'hasAudio':False,'name':SECRET}
        self.project={'id':'fixture','version':1,'name':SECRET,'width':1280,'height':720,'fps':30,
                      'tracks':[{'id':'v','type':'visual'}],
                      'clips':[{'id':'c','trackId':'v','kind':'video','assetId':self.asset['id'],
                                'start':0,'duration':1,'sourceIn':0}],'assets':[self.asset]}
        self.saved=self.root/'projects'/'fixture.cutstudio.json'
        self.saved.write_text(json.dumps(self.project))
        self.original=self.saved.read_bytes()
        self.req=dict(project_id='fixture',start_frame=8,end_frame_exclusive=16,preset='mp4',
                      expected_revision=snapshot_revision(self.project))
        self.dest=self.root/'mcp-render-output'

    def store(self):
        store=ApprovedRangeRenderStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        return store

    def test_real_stdio_exact_read_only_status_with_no_media(self):
        async def run():
            async with stdio_client(cli(self.root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    self.assertNotIn(STATUS,{x.name for x in (await client.list_tools()).tools})
            async with stdio_client(cli(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tool=next(x for x in (await client.list_tools()).tools if x.name==STATUS)
                    self.assertTrue(tool.annotations.read_only_hint)
                    self.assertFalse(tool.annotations.open_world_hint)
                    out=await client.call_tool(STATUS,self.req)
                    self.assertFalse(out.is_error,out)
                    self.assertEqual(out.structured_content,{'ok':True,'kind':'approved_range_render_status',
                        'projectId':'fixture','revision':self.req['expected_revision'],'startFrame':8,
                        'endFrameExclusive':16,'preset':'mp4','state':'not_consumed','receipt':None})
                    for extra, code in (({'start_frame':9},'RENDER_NOT_APPROVED'),
                        ({'expected_revision':'sha256:'+'0'*64},'RENDER_NOT_APPROVED'),
                        ({'path':PRIVATE_PATH},'INVALID_RENDER_STATUS_ARGUMENTS'),
                        ({'start_frame':True},'INVALID_RENDER_STATUS_ARGUMENTS')):
                        out=await client.call_tool(STATUS,self.req | extra)
                        self.assertTrue(out.is_error,out)
                        self.assertIn(code,out.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,out.model_dump_json())
                    self.saved.write_text(json.dumps(self.project | {'name':'changed'}))
                    out=await client.call_tool(STATUS,self.req)
                    self.assertTrue(out.is_error,out)
                    self.assertIn('REVISION_MISMATCH',out.model_dump_json())
                    self.saved.write_bytes(self.original)
                    self.dest.chmod(0o755)
                    out=await client.call_tool(STATUS,self.req)
                    self.assertTrue(out.is_error,out)
                    self.assertIn('RENDER_ROOT_NOT_PRIVATE',out.model_dump_json())

        asyncio.run(run())
        self.assertEqual(self.saved.read_bytes(),self.original)
        self.assertEqual(list(self.dest.iterdir()),[])
        self.assertEqual(list((self.root/'media').iterdir()),[])

    def test_publication_receipt_is_not_media_or_existence_probe(self):
        store=self.store()
        failure=self.store()
        prototype=b'test publication bytes, not media'
        def fake_encode(project,assets,region,output):
            output.write_bytes(prototype)
        for obj,error in ((store,None),(failure,ReadFault('LOCAL_RENDER_FAILED'))):
            with (patch.object(obj,'_stage_inputs',return_value={self.asset['id']:object()}),
                  patch.object(obj,'_encode',side_effect=error or fake_encode),
                  patch('subprocess.Popen',side_effect=AssertionError('must never spawn'))):
                if error:
                    with self.assertRaisesRegex(ReadFault,'^LOCAL_RENDER_FAILED$'):
                        obj.render_approved_range(**self.req)
                else:
                    result=obj.render_approved_range(**self.req)
        out=self.dest/(result['outputId']+'.mp4')
        self.assertEqual(out.read_bytes(),prototype)
        out.unlink()
        with patch('subprocess.Popen',side_effect=AssertionError('must never spawn')):
            data=store.get_approved_range_render_status(**self.req)
            consumed=failure.get_approved_range_render_status(**self.req)
            self.assertEqual(data['state'],'published')
            self.assertEqual(data['receipt'],{'outputId':result['outputId'],'sizeBytes':len(prototype)})
            self.assertEqual(consumed['state'],'consumed_without_receipt')
            self.assertIsNone(consumed['receipt'])
            data['receipt'].clear()
            self.assertEqual(store.get_approved_range_render_status(**self.req)['receipt']['outputId'],result['outputId'])
        self.assertEqual(self.saved.read_bytes(),self.original)
