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
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedMarkerOmitCopyStore

PREVIEW='preview_marker_omission'
APPLY='apply_approved_marker_omit_copy'


class MCPMarkerOmitQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.project=project('fixture')
        self.project['markers']=[{'id':f'm{i}','time':(i >= 97)/30,'name':SECRET+str(i)} for i in range(100)]
        self.src=write(self.folder,'fixture',self.project)
        self.original=self.src.read_bytes()
        self.args=dict(project_id='fixture',marker_id='m0',frame=0,expected_revision=snapshot_revision(self.project))

    def test_actual_sdk_scope_and_unchanged_except_exact_marker(self):
        async def run():
            flag='--approve-marker-omit-copy'
            async with stdio_client(parameters(self.root,'--enable-marker-omission-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    options={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(options[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,options)
                    request={key:val for key,val in self.args.items() if key!='frame'}
                    reply=await client.call_tool(PREVIEW,request)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['frame'],preview['markerCountBefore'],preview['plannedMarkerCount'],
                                      preview['remainingSameFrameMarkerCount']),(0,100,99,96))
                    for field in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(field,reply.model_dump_json())
                    bad=await client.call_tool(PREVIEW,request|{'marker_id':'unavailable'})
                    self.assertTrue(bad.is_error,bad)
                    self.assertIn('MARKER_UNAVAILABLE',bad.model_dump_json())
                    bad=await client.call_tool(PREVIEW,request|{'frame':0})
                    self.assertTrue(bad.is_error,bad)
                    self.assertIn('INVALID_MARKER_OMISSION_PREVIEW_ARGUMENTS',bad.model_dump_json())
            async with stdio_client(parameters(self.root,flag,'fixture','m0','0',self.args['expected_revision'])) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.args|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await reject({'marker_id':'m1'},'MARKER_OMIT_NOT_APPROVED')
                    await reject({'frame':1},'MARKER_OMIT_NOT_APPROVED')
                    await reject({'frame':True},'INVALID_MARKER_OMIT_COPY_ARGUMENTS')
                    await reject({'name':PRIVATE_PATH},'INVALID_MARKER_OMIT_COPY_ARGUMENTS')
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
                    for key in ('markerId','fps','frame','markerCountBefore','plannedMarkerCount','remainingSameFrameMarkerCount'):
                        self.assertEqual(result[key],preview[key])
                    file=self.folder/(result['projectId']+SUFFIX)
                    raw=json.loads(file.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    del expected['markers'][0]
                    self.assertEqual(raw,expected)
                    self.assertEqual(snapshot_revision(raw),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            async with stdio_client(parameters(self.root,flag,'fixture','m0','1',self.args['expected_revision'])) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    out=await client.call_tool(APPLY,self.args|{'frame':1})
                    self.assertTrue(out.is_error,out)
                    self.assertIn('MARKER_FRAME_MISMATCH',out.model_dump_json())
            self.assertCountEqual(list(self.folder.iterdir()),[self.src,file])
        asyncio.run(run())
        self.assertEqual(self.src.read_bytes(),self.original)

    def test_pinned_scope_and_no_overwrite(self):
        obj=ApprovedMarkerOmitCopyStore(self.root,tuple(self.args.values()))
        self.addCleanup(obj.close)
        dest=self.folder/('a'*32+SUFFIX)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'keep')
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=c*32) for c in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                obj.apply_approved_marker_omit_copy(**self.args)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'keep')
        self.folder.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^COPY_ROOT_NOT_PRIVATE$'):
            obj.apply_approved_marker_omit_copy(**self.args)
        self.assertEqual(self.src.read_bytes(),self.original)
        self.assertCountEqual(self.folder.iterdir(),[self.src,dest])
