"""Actual SDK protocol + atomic copy guards. Only temporary fixtures are used."""
import asyncio
import json
from pathlib import Path
import os
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

from test_mcp_readonly import (ClientSession, StdioServerParameters, stdio_client,
                              MCPError, ROOT, SECRET, PRIVATE_PATH, project, write)
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedSplitCopyStore

ACTION = 'apply_approved_split_copy'


def request(data, ident='demo', clip='clip-video', frame=6):
    return dict(project_id=ident, clip_id=clip, at_frame=frame, expected_revision=snapshot_revision(data))


def approved_args(r):
    return ('--approve-split-copy', r['project_id'], r['clip_id'], str(r['at_frame']), r['expected_revision'])


def parameters(root, *flags):
    return StdioServerParameters(command=sys.executable,
        args=['-B', str(ROOT / 'cutstudio_mcp.py'), '--data-root', str(root), *flags],
        env={'PYTHONDONTWRITEBYTECODE':'1'})


async def bridge(root, args):
    async with stdio_client(parameters(root,*approved_args(args))) as (recv, send):
        async with ClientSession(recv, send, read_timeout_seconds=8) as client:
            await client.initialize()
            preview=await client.call_tool('preview_split',args)
            assert not preview.is_error, preview
            copied=await client.call_tool(ACTION,args)
            assert not copied.is_error, copied
            return {'preview':preview.structured_content,'copy':copied.structured_content}


class ApprovedTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.folder=self.root/'projects'
        self.folder.mkdir()
        self.source=project('demo')
        self.source['tracks'][0]['locked']=False
        self.file=write(self.folder,'demo',self.source)
        self.bytes=self.file.read_bytes()
        self.args=request(self.source)

    def tearDown(self):
        self.tmp.cleanup()

    def store(self):
        store=ApprovedSplitCopyStore(self.root,tuple(self.args.values()))
        self.addCleanup(store.close)
        return store

    def test_protocol_default_and_scoped_real_write(self):
        other=project('other')
        other['tracks'][0]['locked']=False
        other_file=write(self.folder,'other',other)
        other_before=other_file.read_bytes()

        async def no_extra_tool():
            async with stdio_client(parameters(self.root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    assert {t.name for t in (await c.list_tools()).tools} == {'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch'}
                    try: self.assertTrue((await c.call_tool(ACTION,self.args)).is_error)
                    except MCPError: pass
        asyncio.run(no_extra_tool())
        self.assertCountEqual(list(self.folder.iterdir()),[self.file,other_file])

        async def scoped():
            async with stdio_client(parameters(self.root,*approved_args(self.args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),{'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch',ACTION})
                    self.assertFalse(tools[ACTION].annotations.read_only_hint)
                    self.assertFalse(tools[ACTION].annotations.destructive_hint)
                    async def err(args,code):
                        out=await c.call_tool(ACTION,args)
                        self.assertTrue(out.is_error,out)
                        msg=out.model_dump_json()
                        self.assertIn(code,msg)
                        self.assertNotIn(SECRET,msg)
                        self.assertNotIn(PRIVATE_PATH,msg)
                    await err(self.args | {'project_id': 'other'},'SPLIT_NOT_APPROVED')
                    await err(self.args | {'at_frame': 7},'SPLIT_NOT_APPROVED')
                    await err(self.args | {'clip_id': 'clip-audio'},'SPLIT_NOT_APPROVED')
                    await err(self.args | {'expected_revision': 'sha256:'+'0'*64},'SPLIT_NOT_APPROVED')
                    await err(self.args | {'filename': PRIVATE_PATH},'INVALID_COPY_ARGUMENTS')
                    await err(self.args | {'project_id': PRIVATE_PATH},'INVALID_COPY_ARGUMENTS')
                    await err(self.args | {'at_frame': True},'INVALID_COPY_ARGUMENTS')
                    self.assertCountEqual(list(self.folder.iterdir()),[self.file,other_file])
                    stale=self.source | {'name':'Changed while host was open'}
                    os.replace(write(self.root,'demo',stale),self.file)
                    await err(self.args,'REVISION_MISMATCH')
                    self.assertCountEqual(list(self.folder.iterdir()),[self.file,other_file])
                    self.file.write_bytes(self.bytes)
                    preview=(await c.call_tool('preview_split',self.args)).structured_content
                    reply=await c.call_tool(ACTION,self.args)
                    self.assertFalse(reply.is_error,reply)
                    msg=reply.model_dump_json()
                    for forbidden in (SECRET,PRIVATE_PATH,'synthetic-asset'):
                        self.assertNotIn(forbidden,msg)
                    result=reply.structured_content
                    self.assertEqual(result['before'],preview['before'])
                    self.assertEqual(result['changes'],[preview['changes'][0],preview['changes'][1] |
                        {'clipId':result['changes'][1]['clipId']}])
                    for ident in (result['projectId'],result['changes'][1]['clipId']):
                        self.assertEqual(UUID(ident).version,4)
                    self.assertEqual(result['sourceRevision'],self.args['expected_revision'])
                    out=self.folder/(result['projectId']+SUFFIX)
                    self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
                    self.assertEqual(out.stat().st_nlink,1)
                    native=json.loads(out.read_bytes())
                    self.assertEqual(native['id'],result['projectId'])
                    self.assertEqual(snapshot_revision(native),result['revision'])
                    self.assertEqual(native['assets'],self.source['assets'])
                    self.assertEqual(native['markers'],self.source['markers'])
                    await err(self.args,'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(list(self.folder.iterdir()),[self.file,other_file,out])
        asyncio.run(scoped())
        self.assertEqual(self.file.read_bytes(),self.bytes)
        self.assertEqual(other_file.read_bytes(),other_before)

    def test_source_changed_after_staging_and_before_link(self):
        store=self.store()
        changed=json.dumps(self.source|{'name':'concurrent save'}).encode()
        fsync=os.fsync
        def intercept(fd):
            fsync(fd)
            candidate=self.root/'concurrent'
            candidate.write_bytes(changed)
            os.replace(candidate,self.file)
        with patch('mcp_split_copy_store.os.fsync',side_effect=intercept):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.apply_approved_split_copy(**self.args)
        self.assertEqual(self.file.read_bytes(),changed)
        self.assertEqual(list(self.folder.iterdir()),[self.file])

    def test_replacement_while_final_snapshot_is_being_validated(self):
        store=self.store()
        read=store._read
        changed=json.dumps(self.source|{'name':'replaced during final read'}).encode()
        def intercept(ident, **kwargs):
            val=read(ident,**kwargs)
            if not kwargs.get('include_project'):
                candidate=self.root/'race'
                candidate.write_bytes(changed)
                os.replace(candidate,self.file)
            return val
        with patch.object(store,'_read',side_effect=intercept):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.apply_approved_split_copy(**self.args)
        self.assertEqual(self.file.read_bytes(),changed)
        self.assertEqual(list(self.folder.iterdir()),[self.file])

    def test_no_replace_even_with_destination_symlink(self):
        store=self.store()
        sentinel=self.root/'untouchable'
        sentinel.write_bytes(b'do not touch')
        race=self.folder/('1'*32+SUFFIX)
        race.symlink_to(sentinel)
        from types import SimpleNamespace
        uuids=[SimpleNamespace(hex=str(i)*32) for i in range(1,4)]
        with patch('mcp_split_copy_store.uuid4',side_effect=uuids):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_split_copy(**self.args)
        self.assertTrue(race.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'do not touch')
        self.assertEqual(self.file.read_bytes(),self.bytes)
        self.assertCountEqual(list(self.folder.iterdir()),[race,self.file])

    def test_descriptor_pinning_and_nonprivate_root(self):
        store=self.store()
        self.folder.chmod(0o777)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            self.store()
        self.folder.chmod(0o755)
        moved=self.root/'pinned'
        self.folder.rename(moved)
        self.folder.mkdir()
        replacement=write(self.folder,'demo',self.source|{'name':'different directory'})
        before=replacement.read_bytes()
        out=store.apply_approved_split_copy(**self.args)
        self.assertTrue((moved/(out['projectId']+SUFFIX)).is_file())
        self.assertEqual((moved/self.file.name).read_bytes(),self.bytes)
        self.assertEqual(replacement.read_bytes(),before)
        self.assertEqual(list(self.folder.iterdir()),[replacement])

    def test_planner_denials_write_nothing(self):
        for frame,locked,code in ((0,False,'FRAME_NOT_INTERIOR'),(6,True,'TRACK_LOCKED')):
            self.source['tracks'][0]['locked']=locked
            write(self.folder,'demo',self.source)
            self.args=request(self.source,frame=frame)
            with self.assertRaises(ReadFault) as ctx:
                self.store().apply_approved_split_copy(**self.args)
            self.assertEqual(str(ctx.exception),code)
            self.assertEqual(list(self.folder.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        sys.stdout.write(json.dumps(asyncio.run(bridge(sys.argv[2],json.loads(sys.argv[3])))))
    else:
        unittest.main()
