"""Official SDK tests for exact read-only/approved existing marker movement."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write
from marker_placement import move_bounds
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedMarkerMoveCopyStore

PREVIEW='preview_marker_move'
APPLY='apply_approved_marker_move_copy'


class MCPMarkerMoveQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.project=project('fixture')
        self.project['markers']=[{'id':f'm{i}','time':(i >= 97)/30,'name':SECRET+str(i)} for i in range(100)]
        self.src=write(self.folder,'fixture',self.project)
        self.original=self.src.read_bytes()
        self.args=dict(project_id='fixture',marker_id='m0',target_frame=1,expected_revision=snapshot_revision(self.project))

    def test_native_browser_boundary_vectors(self):
        rows=json.loads((ROOT/'qa/fixtures/marker-move.json').read_text())
        for row in rows:
            self.assertEqual(move_bounds(row['count'],row['fps'],row['before'],row['target']),row['error'])

    def test_actual_sdk_scope_and_unchanged_except_marker_time(self):
        async def run():
            flag='--approve-marker-move-copy'
            async with stdio_client(parameters(self.root,'--enable-marker-move-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    options={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(options[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,options)
                    reply=await client.call_tool(PREVIEW,self.args)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['fromFrame'],preview['targetFrame'],preview['targetPeerCount'],preview['markerCount']),
                                     (0,1,3,100))
                    for field in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(field,reply.model_dump_json())
                    for extra,code in (({'target_frame':0},'MARKER_MOVE_NO_CHANGE'),
                                      ({'marker_id':'unavailable'},'MARKER_UNAVAILABLE'),
                                      ({'target_frame':54001},'MARKER_FRAME_INVALID')):
                        reply=await client.call_tool(PREVIEW,self.args|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            async with stdio_client(parameters(self.root,flag,'fixture','m0','1',self.args['expected_revision'])) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.args|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await reject({'marker_id':'m1'},'MARKER_MOVE_NOT_APPROVED')
                    await reject({'target_frame':0},'MARKER_MOVE_NOT_APPROVED')
                    await reject({'target_frame':True},'INVALID_MARKER_MOVE_COPY_ARGUMENTS')
                    await reject({'name':PRIVATE_PATH},'INVALID_MARKER_MOVE_COPY_ARGUMENTS')
                    edited=json.loads(self.original)
                    edited['markers'][0]['name']='new text changes revision'
                    self.src.write_text(json.dumps(edited))
                    await reject({},'REVISION_MISMATCH')
                    self.src.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.args)
                    self.assertFalse(reply.is_error,reply)
                    for field in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(field,reply.model_dump_json())
                    result=reply.structured_content
                    self.assertEqual(result['sourceRevision'],preview['revision'])
                    for key in ('markerId','fps','fromFrame','targetFrame','markerCount','targetPeerCount'):
                        self.assertEqual(result[key],preview[key])
                    file=self.folder/(result['projectId']+SUFFIX)
                    raw=json.loads(file.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['markers'][0]['time']=1/30
                    self.assertEqual(raw,expected)
                    self.assertEqual(snapshot_revision(raw),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(list(self.folder.iterdir()),[self.src,file])
        asyncio.run(run())
        self.assertEqual(self.src.read_bytes(),self.original)

    def test_pinned_scope_and_no_overwrite(self):
        obj=ApprovedMarkerMoveCopyStore(self.root,tuple(self.args.values()))
        self.addCleanup(obj.close)
        dest=self.folder/('a'*32+SUFFIX)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'keep')
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=c*32) for c in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                obj.apply_approved_marker_move_copy(**self.args)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'keep')
        self.folder.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            obj.apply_approved_marker_move_copy(**self.args)
        self.assertEqual(self.src.read_bytes(),self.original)
        self.assertCountEqual(self.folder.iterdir(),[self.src,dest])
