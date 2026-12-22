"""Pure contract fixtures and official SDK exact-snapshot / approved-copy QA."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
from types import SimpleNamespace

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write
from marker_placement import frame_bounds
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedMarkerCopyStore

PREVIEW='preview_marker_placement'
APPLY='apply_approved_marker_copy'


class MCPMarkerTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['markers']=[{'id':f'm{i}','time':0,'name':SECRET} for i in range(99)]
        self.src=write(self.folder,'fixture',self.source)
        self.original=self.src.read_bytes()
        self.r=dict(project_id='fixture',frame=0,marker_kind='plain',expected_revision=snapshot_revision(self.source))

    def test_common_browser_native_bounds(self):
        for row in json.loads((ROOT/'qa/fixtures/marker-placement.json').read_text()):
            self.assertEqual(frame_bounds(row['count'],row['fps'],row['frame'],row['kind']),row['error'])

    def test_stdio_preview_then_exact_copy_without_label_or_mutation(self):
        flags=('--approve-marker-copy','fixture','0','plain',self.r['expected_revision'])

        async def run():
            async with stdio_client(parameters(self.root,'--enable-marker-placement-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(listed[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,listed)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    quote=reply.structured_content
                    self.assertEqual(quote['markerCountBefore'],99)
                    self.assertEqual(quote['plannedMarkerCount'],100)
                    self.assertEqual(quote['sameFrameMarkerCount'],99)
                    self.assertNotIn(SECRET,reply.model_dump_json())
                    bad=await client.call_tool(PREVIEW,self.r|{'label':PRIVATE_PATH})
                    self.assertTrue(bad.is_error,bad)
                    self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                    self.assertEqual(list(self.folder.iterdir()),[self.src])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def err(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await err({'frame':1},'MARKER_NOT_APPROVED')
                    await err({'project_id':'other'},'MARKER_NOT_APPROVED')
                    await err({'expected_revision':'sha256:'+'0'*64},'MARKER_NOT_APPROVED')
                    await err({'marker_kind':'chapter'},'INVALID_MARKER_COPY_ARGUMENTS')
                    await err({'name':PRIVATE_PATH},'INVALID_MARKER_COPY_ARGUMENTS')
                    await err({'frame':True},'INVALID_MARKER_COPY_ARGUMENTS')
                    self.src.write_text(json.dumps(self.source|{'name':'changed'}))
                    await err({},'REVISION_MISMATCH')
                    self.src.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    result=reply.structured_content
                    for key in ('fps','frame','markerKind','markerCountBefore','plannedMarkerCount','sameFrameMarkerCount'):
                        self.assertEqual(result[key],quote[key])
                    self.assertNotIn(SECRET,reply.model_dump_json())
                    self.assertEqual(UUID(result['projectId']).version,4)
                    self.assertEqual(UUID(result['markerId']).version,4)
                    self.assertEqual(result['sourceRevision'],self.r['expected_revision'])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    saved=json.loads(dest.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['markers'].append({'id':result['markerId'],'name':'마커','time':0})
                    self.assertEqual(saved,expected)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await err({},'APPROVAL_ALREADY_USED')
                    cap=await client.call_tool(PREVIEW,{'project_id':saved['id'],'expected_revision':result['revision'],
                                                       'frame':0,'marker_kind':'plain'})
                    self.assertTrue(cap.is_error,cap)
                    self.assertIn('MARKER_LIMIT',cap.model_dump_json())
                    self.assertCountEqual(self.folder.iterdir(),[self.src,dest])
        asyncio.run(run())
        self.assertEqual(self.src.read_bytes(),self.original)

    def test_collision_cannot_replace_existing_link(self):
        store=ApprovedMarkerCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        dest=self.folder/('a'*32+SUFFIX)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'must remain')
        dest.symlink_to(sentinel)
        ids=[SimpleNamespace(hex=c*32) for c in 'abc']
        with patch('mcp_split_copy_store.uuid4',side_effect=ids):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_marker_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'must remain')
        self.assertEqual(self.src.read_bytes(),self.original)
        self.assertCountEqual(self.folder.iterdir(),[self.src,dest])
