"""Actual MCP SDK and saved native / browser CUT-15 geometry fixtures."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edit_preflight import preview_slip_clip
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedSlipCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_slip_clip'
APPLY='apply_approved_slip_copy'


class SlipCopyQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.req=dict(project_id='fixture',clip_id='clip-video',track_id='v1',delta_frames=-5,
                      expected_revision=snapshot_revision(self.source))

    def test_native_shared_browser_geometry_vectors(self):
        for r in json.loads((ROOT/'qa/fixtures/slip-parity.json').read_text()):
            fps=r['fps']; kind=r['kind']
            clip=dict(id='target',kind=kind,trackId='track',assetId='media',start=r['start']/fps,
                      duration=r['length']/fps,sourceIn=r['source']/fps)
            if r.get('retime'):clip['ratePercent']=125
            if r.get('linked'):clip['avPeerId']='peer'
            if r.get('fade'):clip['fadeIn']=.1
            if r.get('transition'):clip['transition']={'fromId':'peer'}
            clips=[clip]
            if r.get('overlap'):clips.append(clip|{'id':'peer','start':(r['start']+1)/fps})
            p=dict(id='fixture',version=1,fps=fps,clips=clips,
                   assets=[dict(id='media',type=kind,duration=r['available']/fps)],
                   tracks=[dict(id='track',type='audio' if kind=='audio' else 'visual',locked=bool(r.get('locked')))])
            result=preview_slip_clip(p,dict(projectId='fixture',clipId='target',deltaFrames=r['delta'],
                                              expectedRevision=snapshot_revision(p)))
            if r.get('native'):
                self.assertEqual(result['error']['code'],r['native'],r)
            else:
                self.assertTrue(result['ok'],result)
                row,=result['changes']
                self.assertEqual(tuple(row[k] for k in ('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')),
                                 (r['start'],r['start']+r['length'],r['after'],r['after']+r['length']))

    def test_sdk_scope_preview_and_source_only_copy(self):
        async def run():
            revision=self.req['expected_revision']
            flags=('--approve-slip-copy','fixture','clip-video','v1','-5',revision)
            async with stdio_client(parameters(self.root,'--enable-slip-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(listed[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,listed)
                    request={k:v for k,v in self.req.items() if k!='track_id'}
                    reply=await client.call_tool(PREVIEW,request)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertNotIn(SECRET,reply.model_dump_json())
                    row,=preview['changes']
                    self.assertEqual((row['sequenceInFrame'],row['sequenceOutFrame'],row['sourceInFrame'],row['sourceOutFrame']),
                                     (0,15,25,40))
                    for d,code in ((0,'SLIP_NO_CHANGE'),(-31,'SLIP_SOURCE_RANGE_INVALID'),(46,'SLIP_SOURCE_RANGE_INVALID')):
                        reply=await client.call_tool(PREVIEW,request|{'delta_frames':d})
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.req|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'delta_frames':5},{'track_id':'a1'},{'clip_id':'clip-audio'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'SLIP_NOT_APPROVED')
                    await reject({'delta_frames':True},'INVALID_SLIP_COPY_ARGUMENTS')
                    await reject({'destination':PRIVATE_PATH},'INVALID_SLIP_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.req)
                    self.assertFalse(reply.is_error,reply)
                    for value in (SECRET,PRIVATE_PATH,'synthetic-asset',str(self.root)):
                        self.assertNotIn(value,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('before','changes','deltaFrames','ripple','fps'):
                        self.assertEqual(result[key],preview[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    native=json.loads(dest.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['clips'][0]['sourceIn']=25/30
                    self.assertEqual(native,expected)
                    self.assertEqual(snapshot_revision(native),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            async with stdio_client(parameters(self.root,'--approve-slip-copy','fixture','clip-video','a1','-5',revision)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,self.req|{'track_id':'a1'})
                    self.assertTrue(reply.is_error,reply)
                    self.assertIn('TRACK_MISMATCH',reply.model_dump_json())
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_atomic_destination_collision_does_not_replace(self):
        store=ApprovedSlipCopyStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        dest=self.folder/('a'*32+SUFFIX)
        sentinel=self.root/'sentinel'
        sentinel.write_bytes(b'keep intact')
        dest.symlink_to(sentinel)
        ids=[SimpleNamespace(hex=letter*32) for letter in 'ab']
        with patch('mcp_split_copy_store.uuid4',side_effect=ids):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_slip_copy(**self.req)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'keep intact')
        self.assertEqual(self.file.read_bytes(),self.original)
