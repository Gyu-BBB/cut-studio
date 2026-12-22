"""Official SDK and inert fixture regression for one explicitly approved copy."""
import asyncio
import json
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
from mcp_split_copy_store import ApprovedDuplicateCopyStore

ACTION='apply_approved_duplicate_copy'


class DuplicateCopyQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('demo')
        self.source['tracks'][0]['locked']=False
        self.file=write(self.folder,'demo',self.source)
        self.original=self.file.read_bytes()
        self.req=dict(project_id='demo',clip_id='clip-video',track_id='v1',target_start_frame=30,
                      expected_revision=snapshot_revision(self.source))

    def flags(self,**overrides):
        return ('--approve-duplicate-copy',*(str(v) for v in (self.req|overrides).values()))

    def test_official_stdio_matches_duplicate_preview_and_preserves_original(self):
        async def run():
            async with stdio_client(parameters(self.root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    default={t.name for t in (await client.list_tools()).tools}
                    self.assertNotIn(ACTION,default)
            async for client in self.scoped():
                listing={t.name:t for t in (await client.list_tools()).tools}
                self.assertEqual(set(listing),default|{ACTION})
                self.assertFalse(listing[ACTION].annotations.read_only_hint)
                self.assertFalse(listing[ACTION].annotations.open_world_hint)
                for key,val in (('project_id','other'),('clip_id','clip-audio'),('track_id','a1'),
                                ('target_start_frame',31),('expected_revision','sha256:'+'0'*64)):
                    await self.error(client,self.req|{key:val},'DUPLICATE_NOT_APPROVED')
                for overrides in ({'target_start_frame':True},{'destination':PRIVATE_PATH},{'track_id':PRIVATE_PATH}):
                    await self.error(client,self.req|overrides,'INVALID_DUPLICATE_COPY_ARGUMENTS')
                self.file.write_text(json.dumps(self.source|{'name':'changed since approval'}))
                await self.error(client,self.req,'REVISION_MISMATCH')
                self.assertEqual(list(self.folder.iterdir()),[self.file])
                self.file.write_bytes(self.original)

                pr=self.req.copy()
                pr.pop('track_id')
                preview=(await client.call_tool('preview_duplicate_clip',pr)).structured_content
                reply=await client.call_tool(ACTION,self.req)
                self.assertFalse(reply.is_error,reply)
                for value in (SECRET,PRIVATE_PATH,str(self.root),'synthetic-asset'):
                    self.assertNotIn(value,reply.model_dump_json())
                r=reply.structured_content
                for field in ('before','ripple','fps'):
                    self.assertEqual(r[field],preview[field])
                clip_id=r['changes'][0]['clipId']
                self.assertEqual(UUID(clip_id).version,4)
                self.assertNotEqual(clip_id,r['projectId'])
                self.assertEqual(r['changes'],[preview['changes'][0]|{'clipId':clip_id}])
                self.assertEqual(r['changes'][0]['sourceInFrame'],30)
                self.assertEqual(r['changes'][0]['sequenceOutFrame'],45)
                self.assertEqual(UUID(r['projectId']).version,4)
                output=self.folder/(r['projectId']+SUFFIX)
                expected=json.loads(self.original)
                expected['id']=r['projectId']
                expected['clips'].insert(1,expected['clips'][0]|{'id':clip_id,'start':1.0})
                result=json.loads(output.read_bytes())
                self.assertEqual(result,expected)
                self.assertEqual(snapshot_revision(result),r['revision'])
                self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
                self.assertEqual(output.stat().st_nlink,1)
                await self.error(client,self.req,'APPROVAL_ALREADY_USED')
            for override,code in (({'target_start_frame':20},'DUPLICATE_OVERLAP'),({'target_start_frame':2},'DUPLICATE_OVERLAP'),
                                  ({'track_id':'a1'},'TRACK_MISMATCH')):
                async for client in self.scoped(**override):
                    await self.error(client,self.req|override,code)
            self.assertCountEqual(self.folder.iterdir(),[self.file,output])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    async def scoped(self,**overrides):
        async with stdio_client(parameters(self.root,*self.flags(**overrides))) as (recv,send):
            async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                await client.initialize()
                yield client

    async def error(self,client,request,code):
        reply=await client.call_tool(ACTION,request)
        self.assertTrue(reply.is_error,reply)
        self.assertIn(code,reply.model_dump_json())
        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())

    def test_no_overwrite_or_unshared_directory_permission_regression(self):
        store=ApprovedDuplicateCopyStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        occupied=self.folder/('1'*32+SUFFIX)
        sentinel=self.root/'unchanged'
        sentinel.write_bytes(b'sentinel')
        occupied.symlink_to(sentinel)
        generated=[SimpleNamespace(hex=str(i)*32) for i in (1,2,3)]
        with patch('mcp_split_copy_store.uuid4', return_value=SimpleNamespace(hex='f'*32)):
            with self.assertRaisesRegex(ReadFault,'^ID_COLLISION$'):
                store.apply_approved_duplicate_copy(**self.req)
        with patch('mcp_split_copy_store.uuid4',side_effect=generated):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_duplicate_copy(**self.req)
        self.assertTrue(occupied.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'sentinel')
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertCountEqual(self.folder.iterdir(),[self.file,occupied])
        self.folder.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            store.apply_approved_duplicate_copy(**self.req)
