"""Official SDK stdio, exact shortening geometry, and private publication."""
import asyncio
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client, SECRET, PRIVATE_PATH, project, write
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedTrimCopyStore

ACTION = 'apply_approved_trim_copy'


class TrimCopyTest(unittest.TestCase):
    def setUp(self):
        temp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(temp)
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('demo')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(start=6/30,duration=13/30,sourceIn=11/30)
        self.file=write(self.folder,'demo',self.source)
        self.text=self.file.read_bytes()
        self.req=dict(project_id='demo',clip_id='clip-video',start_frame=8,end_frame_exclusive=17,
                      expected_revision=snapshot_revision(self.source))

    def flags(self, **changes):
        return ('--approve-trim-copy', *(str(v) for v in (self.req | changes).values()))

    def store(self):
        store=ApprovedTrimCopyStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        return store

    def test_stdio_keeps_default_read_only_and_shares_trim_planner_geometry(self):
        async def run():
            async with stdio_client(parameters(self.root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    default={t.name for t in (await client.list_tools()).tools}
                    self.assertNotIn(ACTION,default)
            async with stdio_client(parameters(self.root,*self.flags())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertEqual(set(tools),default|{ACTION})
                    self.assertFalse(tools[ACTION].annotations.read_only_hint)
                    self.assertFalse(tools[ACTION].annotations.open_world_hint)

                    async def error(args,code):
                        reply=await client.call_tool(ACTION,args)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                    for key,value in (('project_id','other'),('clip_id','clip-audio'),
                                      ('start_frame',9),('end_frame_exclusive',16),
                                      ('expected_revision','sha256:'+'0'*64)):
                        await error(self.req | {key:value},'TRIM_NOT_APPROVED')
                    for extra in ({'start_frame':True},{'destination':PRIVATE_PATH},
                                  {'project_id':PRIVATE_PATH},{'end_frame_exclusive':'17'}):
                        await error(self.req | extra,'INVALID_TRIM_COPY_ARGUMENTS')
                    stale=write(self.root,'demo',self.source | {'name':'resaved'})
                    os.replace(stale,self.file)
                    await error(self.req,'REVISION_MISMATCH')
                    self.assertEqual(list(self.folder.iterdir()),[self.file])
                    self.file.write_bytes(self.text)
                    preview=(await client.call_tool('preview_trim',self.req)).structured_content
                    reply=await client.call_tool(ACTION,self.req)
                    self.assertFalse(reply.is_error,reply)
                    for private in (SECRET, PRIVATE_PATH, str(self.root), 'synthetic-asset'):
                        self.assertNotIn(private,reply.model_dump_json())
                    data=reply.structured_content
                    for field in ('before','changes','ripple','fps'):
                        self.assertEqual(data[field],preview[field])
                    self.assertEqual(UUID(data['projectId']).version,4)
                    out=self.folder/(data['projectId']+SUFFIX)
                    self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
                    self.assertEqual(out.stat().st_nlink,1)
                    saved=json.loads(out.read_bytes())
                    expected=json.loads(self.text)
                    expected['id']=data['projectId']
                    expected['clips'][0].update(start=8/30,duration=9/30,sourceIn=13/30)
                    self.assertEqual(saved,expected)
                    self.assertEqual(snapshot_revision(saved),data['revision'])
                    self.assertEqual(self.file.read_bytes(),self.text)
                    await error(self.req,'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(self.folder.iterdir(),[self.file,out])
            async with stdio_client(parameters(self.root,*self.flags(start_frame=6,end_frame_exclusive=19))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(ACTION,self.req|{'start_frame':6,'end_frame_exclusive':19})
                    self.assertTrue(reply.is_error,reply)
                    self.assertIn('TRIM_RANGE_INVALID',reply.model_dump_json())
                    self.assertCountEqual(self.folder.iterdir(),[self.file,out])
        asyncio.run(run())

    def test_symlink_collision_and_directory_permission_changes(self):
        store=self.store()
        dest=self.folder/('1'*32+SUFFIX)
        sentinel=self.root/'sentinel'
        sentinel.write_bytes(b'unchanged')
        dest.symlink_to(sentinel)
        ids=[SimpleNamespace(hex=str(i)*32) for i in (1,2)]
        with patch('mcp_split_copy_store.uuid4',side_effect=ids):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_trim_copy(**self.req)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'unchanged')
        self.assertEqual(self.file.read_bytes(),self.text)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        self.folder.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            store.apply_approved_trim_copy(**self.req)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            self.store()
