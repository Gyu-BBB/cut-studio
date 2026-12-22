"""Official MCP SDK track mixer metadata tests, no media fixtures."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedTrackGainCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write
from track_gain_edit import track_gain_copy

PREVIEW='preview_track_gain'
APPLY='apply_approved_track_gain_copy'


class TrackGainQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['tracks'][1].update(audioGainDb=8.5,audioSolo=True)
        self.source['tracks'].append(dict(id='caption',name=SECRET,type='visual',role='caption'))
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',track_id='a1',gain_tenths_db=-65,expected_revision=snapshot_revision(self.source))

    def test_native_browser_values(self):
        model=json.loads(self.original)
        cases=json.loads((ROOT/'qa/fixtures/track-gain-values.json').read_text())
        ids=['pure1','pure2','pure3','pure4']
        for row,nid in zip(cases,ids):
            request=dict(projectId=model['id'],trackId=row['track'],gainTenthsDb=row['tenths'],
                         expectedRevision=snapshot_revision(model))
            result=track_gain_copy(model,request,new_project_id=nid)
            self.assertTrue(result['ok'],result)
            native=result['project']
            expected=json.loads(json.dumps(model))
            expected['id']=nid
            track=next(t for t in expected['tracks'] if t['id']==row['track'])
            if row['stored'] is None:
                track.pop('audioGainDb',None)
            else:
                track['audioGainDb']=row['stored']
            self.assertEqual(native,expected)
            model=native

    def test_stdio_preview_and_exact_save_copy(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-track-gain-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['beforeGainTenthsDb'],preview['targetGainTenthsDb']),(85,-65))
                    for extra,code in (({'track_id':'caption'},'CAPTION_TRACK_UNSUPPORTED'),
                                       ({'track_id':'unknown'},'TRACK_UNAVAILABLE'),
                                       ({'gain_tenths_db':85},'TRACK_GAIN_NO_CHANGE'),
                                       ({'gain_tenths_db':121},'INVALID_TRACK_GAIN_PREVIEW_ARGUMENTS')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            flags=('--approve-track-gain-copy','fixture','a1','-65',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'track_id':'v1'},{'gain_tenths_db':65},{'project_id':'other'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'TRACK_GAIN_NOT_APPROVED')
                    await reject({'destination':PRIVATE_PATH},'INVALID_TRACK_GAIN_COPY_ARGUMENTS')
                    await reject({'gain_tenths_db':True},'INVALID_TRACK_GAIN_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for val in (PRIVATE_PATH,SECRET,str(self.root),'synthetic-asset'):
                        self.assertNotIn(val,reply.model_dump_json())
                    result=reply.structured_content
                    for k in ('trackId','trackKind','beforeGainTenthsDb','targetGainTenthsDb'):
                        self.assertEqual(result[k],preview[k])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['tracks'][1]['audioGainDb']=-6.5
                    native=json.loads(dest.read_bytes())
                    self.assertEqual(native,expected)
                    self.assertEqual(snapshot_revision(native),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_collision_and_locked_track_are_not_writable(self):
        store=ApprovedTrackGainCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'unchanged')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_track_gain_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'unchanged')
        self.assertEqual(self.file.read_bytes(),self.original)
        locked=json.loads(self.original)
        locked['tracks'][1]['locked']=True
        self.file.write_text(json.dumps(locked))
        request=self.r|{'expected_revision':snapshot_revision(locked)}
        new=ApprovedTrackGainCopyStore(self.root,tuple(request.values()))
        self.addCleanup(new.close)
        with self.assertRaisesRegex(ReadFault,'^TRACK_LOCKED$'):
            new.apply_approved_track_gain_copy(**request)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
